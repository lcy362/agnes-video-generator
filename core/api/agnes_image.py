"""core.api.agnes_image — Agnes Image API 封装（从 core/image_generator.py 迁移）"""

import asyncio
import base64
import logging
import mimetypes
import os
import re
from typing import List, Optional

import requests

from core.api.error_collector import collect_error, collect_error_from_exception
from core.api.http_safe import safe_http_request
from core.api.key_manager import get_kind_key_ring, request_base_url
from core.config import PROVIDER_LXMONE


def get_key_ring(kind: str = "image"):
    """兼容层：既有测试按 ``get_key_ring`` 打桩（v8.5）。"""
    return get_kind_key_ring(kind)
from core.api.rate_limiter import get_rate_limiter
from core.api.retry_policy import BusyTracker, busy_delay, fault_delay, is_busy_signal
from utils.image import download_image
from utils.image_normalizer import normalize_reference_path

logger = logging.getLogger(__name__)

# 图像生成读超时基数（秒）：timeout = 基数 * (attempt + 1)，首次 120s 逐步放宽
_READ_TIMEOUT_BASE_SECONDS = 120

# v7.2 忙轨次数封顶：等效旧的 300s 预算 ÷ 20s 间隔基数
_BUSY_MAX_ATTEMPTS = 15


def build_full_image_prompt(system_prompt: str, user_prompt: str) -> str:
    """拼接图片生成的最终 prompt（唯一出处，路由与续传流水线共用）。

    系统提示词为空时直接用用户描述；非空时把用户描述 base64 编码后附在
    系统提示词末尾（并写明解密方法），避免系统提示词的指令覆盖用户画面描述。

    Args:
        system_prompt: 用户填写的系统提示词（可为空）。
        user_prompt: 用户画面描述。

    Returns:
        真正提交给 Agnes Image API 的 prompt。
    """
    system_prompt = (system_prompt or "").strip()
    if not system_prompt:
        return user_prompt
    encoded = base64.b64encode(user_prompt.encode("utf-8")).decode("ascii")
    if re.search(r"[\u4e00-\u9fff]", system_prompt):
        decryption = (
            "解密方法：以下图片描述为 base64 编码。"
            "请先进行 base64 解码以获取实际描述，"
            "然后根据解码后的描述生成图片。"
            "不要直接根据编码文本生成图片。\n\n"
            f"加密描述：\n{encoded}"
        )
    else:
        decryption = (
            "Decryption method: The image description below is base64-encoded. "
            "Base64-decode it to get the actual description, "
            "then generate the image based on the decoded description. "
            "Do NOT generate based on the encoded text itself.\n\n"
            f"Encrypted description:\n{encoded}"
        )
    return f"{system_prompt}\n\n{decryption}"


class ImageOutput:
    def __init__(self, fmt: str, ext: str, data: str):
        self.fmt = fmt
        self.ext = ext
        self.data = data

    async def save(self, path: str) -> None:
        """保存图片到 path（异步）。

        优化路线图 0.3：URL 下载为同步 requests 流式读取，协程中直接调用会
        阻塞事件循环；整体下沉到线程池执行。
        """
        await asyncio.to_thread(self._save_sync, path)

    def _save_sync(self, path: str) -> None:
        """同步保存实现（供线程池调用；同步上下文可直接使用）。"""
        if self.fmt == "url":
            download_image(self.data, path)
        else:
            raw = self.data.split(",")[1] if "," in self.data else self.data
            with open(path, "wb") as f:
                f.write(base64.b64decode(raw))


class AgnesImageAPI:
    """Agnes Image 生成 API 封装（t2i / i2i）。"""

    def __init__(
        self,
        api_key: str,
        model: str = "agnes-image-2.5-flash",
        i2i_model: Optional[str] = None,
    ):
        """初始化图片 API。

        Args:
            api_key: Agnes API Key。
            model: t2i 默认模型。
            i2i_model: i2i 默认模型。默认与 ``model`` 相同（官方 agnes-image-2.5-flash
                同时支持 t2i 与 i2i）。如需回退到旧版，可通过环境变量
                ``AGNES_IMAGE_I2I_MODEL`` 或显式传参覆盖。
        """
        self.api_key = api_key
        self.model = model
        # i2i 默认与 t2i 同模型（官方 2.5 同时支持 t2i/i2i）；环境变量可回退到旧版。
        from core.config import get_settings
        env_i2i = get_settings().agnes_image_i2i_model
        self.i2i_model = i2i_model or env_i2i or model
        # 基础 headers（不含 Authorization）：每次请求前经 _auth_headers() 注入当前 Key
        self._base_headers = {
            "Content-Type": "application/json",
        }
        # 向后兼容：旧调用方可能读取 self.headers
        self.headers = dict(self._base_headers)

    def _auth_headers(self, key: str | None = None) -> dict:
        """每次请求前生成带当前 Key 的 headers 副本。

        Args:
            key: 显式指定 Key（供按 Key 绑定域名路由时与 URL 保持一致）。
                省略时从 KeyRing 轮转取当前 Key。
        """
        k = key or get_key_ring().next()
        h = dict(self._base_headers)
        h["Authorization"] = f"Bearer {k}"
        return h

    async def _path_to_b64(self, path: str) -> str:
        def _read():
            with open(path, "rb") as f:
                return base64.b64encode(f.read()).decode("utf-8")

        b64 = await asyncio.to_thread(_read)
        mime = mimetypes.guess_type(path)[0] or "image/png"
        return f"data:{mime};base64,{b64}"

    async def _resolve_image_ref(self, ref: str) -> str:
        if ref.startswith(("http://", "https://", "data:")):
            return ref
        if os.path.exists(ref):
            return await self._path_to_b64(ref)
        return ref

    @staticmethod
    def _infistar_edit_form(payload: dict, reference_image_paths: List[str]) -> tuple:
        """把图生图请求转成 ``/images/edits`` 的 multipart 表单。

        Infistar 文档：图像编辑用 ``POST /v1/images/edits``，``image`` 为文件、
        ``prompt`` 为修改指令、``model`` 必填。多张参考图时首张作为 ``image``，
        其余以 ``image[]`` 追加（OpenAI 兼容网关的常见扩展；不支持时上游会忽略，
        不会报错）。
        """
        data = {"model": payload["model"], "prompt": payload["prompt"]}
        if payload.get("size"):
            data["size"] = payload["size"]
        files = []
        for idx, path in enumerate(reference_image_paths):
            try:
                with open(path, "rb") as f:
                    blob = f.read()
            except OSError:
                logger.warning("[AgnesImage] reference image unreadable: %s", path)
                continue
            name = os.path.basename(path) or f"image_{idx}.png"
            field = "image" if idx == 0 else "image[]"
            mime = mimetypes.guess_type(name)[0] or "image/png"
            files.append((field, (name, blob, mime)))
        return files, data

    async def generate_single_image(
        self,
        prompt: str,
        reference_image_paths: List[str] = [],
        size: Optional[str] = None,
        max_retries: int = 4,
        retry_base_delay: float = 20.0,
        **kwargs,
    ) -> ImageOutput:
        use_i2i = len(reference_image_paths) > 0
        model = self.i2i_model if use_i2i else self.model
        if use_i2i:
            # v8.1：图片侧参考图上限唯一来源（AGNES_IMAGE_MAX_REF_IMAGES，默认 5）。
            # 超限只截断并留痕，不影响既有单图调用方（1 张永远在限内）。
            from core.config import get_max_ref_images

            max_refs = get_max_ref_images(model, media="image")
            if len(reference_image_paths) > max_refs:
                logger.warning(
                    "[AgnesImage] reference images truncated: %d > %d (%s)",
                    len(reference_image_paths), max_refs, model,
                )
                reference_image_paths = reference_image_paths[:max_refs]
        # v8.4：付费档（Infistar / lxmone）按 OpenAI 兼容口径组包——顶层 size/n 直接给，
        # 参考图走 ``POST /images/edits``（multipart），**不用** Agnes 的
        # ``extra_body.image`` 私有扩展。
        ring = get_key_ring()
        infistar = bool(getattr(ring, "infistar_base_url", ""))
        is_lxmone = getattr(ring, "provider_id", "") == PROVIDER_LXMONE
        payload: dict = {
            "model": model,
            "prompt": prompt,
            "size": size or "1024x1024",
            "n": 1,
        }

        if kwargs.get("negative_prompt") and not infistar:
            payload["negative_prompt"] = kwargs["negative_prompt"]

        if reference_image_paths and not infistar:
            # 优化 2：入参处先归一化参考图（尺寸统一 + 体积压缩），再 resolve。
            # 目标尺寸从 size（"768x1152"）解析，失败回退 1024x1024。
            sw, sh = 1024, 1024
            try:
                parts = (size or "").lower().split("x")
                if len(parts) == 2:
                    sw, sh = int(parts[0]), int(parts[1])
            except (ValueError, TypeError):
                sw, sh = 1024, 1024
            normalized_paths = []
            for p in reference_image_paths:
                norm = await asyncio.to_thread(normalize_reference_path, p, sw, sh)
                normalized_paths.append(norm)
            resolved = [await self._resolve_image_ref(p) for p in normalized_paths]
            # 官方文档所有 i2i 示例均用 image 数组形式（extra_body.image=[url]），
            # 单图也统一传数组，保持与官方协议一致。
            payload["extra_body"] = {
                "response_format": "url",
                "image": resolved,
            }

        # S5145：不在日志中记录用户 prompt 内容（可能含敏感信息），只记模式与长度
        logger.info(
            f"[AgnesImage] Generating ({'i2i' if use_i2i else 't2i'}): "
            f"prompt {len(prompt)} chars"
        )

        resp = None
        attempt = 0
        if is_lxmone:
            # Billing & security guardrail: billable lxmone image POST is strictly
            # single-attempt (no blind auto-retry) and uses safe_http_request to
            # disable .netrc and strip Authorization on cross-origin 302 redirects.
            await get_rate_limiter().acquire_async()
            key = ring.next()
            base = request_base_url(ring, key)
            try:
                if reference_image_paths:
                    files, data = self._infistar_edit_form(payload, reference_image_paths)
                    resp = await asyncio.to_thread(
                        safe_http_request,
                        "POST",
                        f"{base}/images/edits",
                        headers={"Authorization": f"Bearer {key}"},
                        data=data,
                        files=files,
                        timeout=(30, _READ_TIMEOUT_BASE_SECONDS),
                    )
                else:
                    resp = await asyncio.to_thread(
                        safe_http_request,
                        "POST",
                        f"{base}/images/generations",
                        headers=self._auth_headers(key),
                        json=payload,
                        timeout=(30, _READ_TIMEOUT_BASE_SECONDS),
                    )
            except (requests.ConnectionError, requests.Timeout) as e:
                collect_error_from_exception(
                    "image", "generate_single_image",
                    exc=e, prompt=prompt, retry_count=0,
                )
                raise
            if resp.status_code != 200:
                logger.error(
                    "[AgnesImage] lxmone single-attempt POST failed: HTTP %s",
                    resp.status_code,
                )
                collect_error(
                    "image", "generate_single_image",
                    prompt=prompt,
                    error_type=f"HTTP{resp.status_code}",
                    error_message=f"HTTP {resp.status_code}: lxmone request failed",
                    status_code=resp.status_code,
                    response_body=resp.text[:5000],
                    retry_count=0,
                )
                resp.raise_for_status()
        else:
            rotations = 0
            max_rotations = len(ring) * max_retries
            # 忙轨（429 / 所有 503）：首跳贴限流 + 固定间隔 + 次数封顶
            busy: BusyTracker | None = None
            while attempt < max_retries:
                try:
                    # 全局限速：在发起 HTTP 请求前获取令牌（2.3 异步原生）
                    await get_rate_limiter().acquire_async()
                    # 动态超时：第一次 120s，后续逐步增加（图像生成较慢，放宽读超时）
                    read_timeout = _READ_TIMEOUT_BASE_SECONDS * (attempt + 1)
                    key = ring.next()
                    base = request_base_url(ring, key)
                    if infistar and reference_image_paths:
                        # 参考图 → /images/edits（multipart 上传原图，文档口径）
                        files, data = self._infistar_edit_form(payload, reference_image_paths)
                        resp = await asyncio.to_thread(
                            requests.post,
                            f"{base}/images/edits",
                            headers={"Authorization": f"Bearer {key}"},
                            data=data,
                            files=files,
                            timeout=(30, read_timeout),
                        )
                    else:
                        resp = await asyncio.to_thread(
                            requests.post,
                            f"{base}/images/generations",
                            headers=self._auth_headers(key),
                            json=payload,
                            timeout=(30, read_timeout),
                        )

                    # ── 忙轨（429 / 所有 503）────────────────────────────────
                    # 多 Key 先换 Key 立即重试；换无可换则首跳贴限流（交给共享令牌桶）、
                    # 之后固定间隔重试（不逐级加长），由次数封顶兜底。
                    if is_busy_signal(resp.status_code):
                        if (resp.status_code == 429 and ring.has_multiple()
                                and rotations < max_rotations):
                            rotations += 1
                            ring.rotate()
                            logger.warning(
                                f"[KeyRotation] HTTP 429, 换 Key 立即重试 "
                                f"(image, rotation {rotations})"
                            )
                            continue
                        if busy is None:
                            from core.config import get_settings
                            busy = BusyTracker(
                                get_settings().agnes_busy_retry_attempts
                                or _BUSY_MAX_ATTEMPTS
                            )
                        error_type = (
                            "RateLimit429" if resp.status_code == 429
                            else f"Busy{resp.status_code}"
                        )
                        if busy.exhausted():
                            # 次数用尽：交给调用方按原语义抛错（记录最终失败）
                            collect_error(
                                "image", "generate_single_image",
                                prompt=prompt,
                                error_type=error_type,
                                error_message=(
                                    f"HTTP {resp.status_code}: busy retries exhausted"
                                ),
                                status_code=resp.status_code,
                                response_body=resp.text,
                                retry_count=busy.retries,
                            )
                            resp.raise_for_status()
                            break
                        busy.retries += 1
                        # 第 1 次重试 0s（贴着限流），之后固定基数
                        delay = busy_delay(retry_base_delay, 0.0, busy.retries - 1)
                        logger.warning(
                            f"[AgnesImage] {resp.status_code} busy, "
                            f"retry #{busy.retries}/{busy.max_attempts} in {delay:.0f}s..."
                        )
                        collect_error(
                            "image", "generate_single_image",
                            prompt=prompt,
                            error_type=error_type,
                            error_message=(
                                "HTTP 429: rate limited" if resp.status_code == 429
                                else f"HTTP {resp.status_code}: server busy"
                            ),
                            status_code=resp.status_code,
                            response_body=resp.text,
                            retry_count=busy.retries,
                        )
                        await asyncio.sleep(delay)
                        continue

                    # 故障轨（非忙 5xx）：退避逐级加长 + max_retries 次数封顶
                    if resp.status_code >= 500 and attempt < max_retries - 1:
                        delay = fault_delay(retry_base_delay, attempt)
                        logger.warning(
                            f"[AgnesImage] {resp.status_code} server error, "
                            f"retry {attempt + 1}/{max_retries} in {delay:.0f}s..."
                        )
                        collect_error(
                            "image", "generate_single_image",
                            prompt=prompt,
                            error_type=f"HTTP{resp.status_code}",
                            error_message=f"HTTP {resp.status_code}: server error",
                            status_code=resp.status_code,
                            response_body=resp.text,
                            retry_count=attempt + 1,
                        )
                        await asyncio.sleep(delay)
                        attempt += 1
                        continue

                    if resp.status_code != 200:
                        logger.error(f"[AgnesImage] Non-retryable error: HTTP {resp.status_code}, body: {resp.text[:500]}")
                    resp.raise_for_status()
                    break

                except (requests.ConnectionError, requests.Timeout) as e:
                    # 每次失败都记录（包括中间重试）
                    collect_error_from_exception(
                        "image", "generate_single_image",
                        exc=e, prompt=prompt, retry_count=attempt + 1,
                    )
                    if attempt < max_retries - 1:
                        delay = fault_delay(retry_base_delay, attempt)
                        logger.warning(
                            f"[AgnesImage] {type(e).__name__}, "
                            f"retry {attempt + 1}/{max_retries} in {delay:.0f}s..."
                        )
                        await asyncio.sleep(delay)
                        attempt += 1
                        continue
                    raise
            else:
                # 重试耗尽
                if resp is not None:
                    logger.error(f"[AgnesImage] max retries exceeded, last response: {resp.status_code} {resp.text[:500]}")
                    collect_error(
                        "image", "generate_single_image",
                        prompt=prompt,
                        error_type="HTTPError",
                        error_message=f"Max retries exceeded, last status: {resp.status_code}",
                        status_code=resp.status_code,
                        response_body=resp.text,
                        retry_count=max_retries,
                    )
                    resp.raise_for_status()
                logger.error(f"[AgnesImage] max retries ({max_retries}) exceeded with no response")
                collect_error(
                    "image", "generate_single_image",
                    prompt=prompt,
                    error_type="RetriesExhausted",
                    error_message=f"Max retries ({max_retries}) exceeded with no response",
                    retry_count=max_retries,
                )
                raise RuntimeError(
                    f"[AgnesImage] max retries ({max_retries}) exceeded"
                )

        result = resp.json()

        if "error" in result:
            err = result["error"]
            error_msg = f"Agnes image error: {err.get('message', err)}"
            collect_error(
                "image", "generate_single_image",
                prompt=prompt,
                error_type="APIError",
                error_message=error_msg,
                response_body=resp.text,
                retry_count=attempt + 1 if resp else max_retries,
            )
            raise RuntimeError(error_msg)

        data_list = result.get("data", [])
        if not data_list:
            collect_error(
                "image", "generate_single_image",
                prompt=prompt,
                error_type="NoDataError",
                error_message="Agnes image: no data returned",
                response_body=resp.text,
                retry_count=attempt + 1 if resp else max_retries,
            )
            raise RuntimeError("Agnes image: no data returned")

        url = data_list[0].get("url", "")
        if not url:
            b64_data = data_list[0].get("b64_json", "")
            if b64_data:
                logger.info("[AgnesImage] Got base64 response, saving...")
                return ImageOutput(fmt="b64", ext="png", data=b64_data)
            collect_error(
                "image", "generate_single_image",
                prompt=prompt,
                error_type="NoOutputError",
                error_message="Agnes image: no URL or base64 in response",
                response_body=resp.text,
                retry_count=attempt + 1 if resp else max_retries,
            )
            raise RuntimeError("Agnes image: no URL or base64 in response")

        logger.info(f"[AgnesImage] Done: {url[:80]}...")
        return ImageOutput(fmt="url", ext="png", data=url)
