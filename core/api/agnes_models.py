"""core.api.agnes_models — 拉取 Agnes 可用模型列表（v5.0）

封装 GET /v1/models?all=true，按模型 ID 前缀分组为 text/image/video 三类，
并剔除 ``DEPRECATED_MODELS``（已公告下线，如 agnes-2.5-flash）与
``NON_CHAT_MODELS``（sys1 决策模型，只认 /v1/systemone）。
接口失败（网络/鉴权/非 200）时回退到硬编码默认列表，保证 UI 始终可用。
"""

import logging

import requests

from core.config import (
    DEFAULT_IMAGE_MODEL,
    DEFAULT_TEXT_MODEL,
    DEFAULT_VIDEO_MODEL,
    DEPRECATED_MODELS,
    GREY_RELEASE_TEXT_MODELS,
    NON_CHAT_MODELS,
    get_api_keys,
    get_api_root_for_key,
)

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT = 20

# 分组失败时的兜底列表（只放当前可用的模型；已下线的 2.5 Flash 不再进兜底，
# 否则接口失败时 UI 会推荐一个即将 4xx 的模型）。灰度中的文本模型仍开放可选
# （前端标注「灰度中」，默认值仍是 DEFAULT_TEXT_MODEL）。
_FALLBACK = {
    "text": [DEFAULT_TEXT_MODEL, *GREY_RELEASE_TEXT_MODELS],
    "image": [DEFAULT_IMAGE_MODEL, "agnes-image-2.1-flash", "agnes-image-2.0-flash"],
    "video": [DEFAULT_VIDEO_MODEL],
}


def _classify(model_id: str) -> str:
    """根据模型 ID 前缀判断分组。

    - ``agnes-image*`` → image
    - ``agnes-video*`` → video
    - 其余（如 ``agnes-3.0-flash``）→ text
    """
    if model_id.startswith("agnes-image"):
        return "image"
    if model_id.startswith("agnes-video"):
        return "video"
    return "text"


def fetch_available_models(api_key: str) -> dict:
    """拉取并按类型分组 Agnes 可用模型。

    Args:
        api_key: Agnes API Key（Bearer Token）。

    Returns:
        {"text": [model_id, ...], "image": [...], "video": [...]}
        接口失败（网络/鉴权/非 200）时返回硬编码兜底列表。
    """
    # v8.5：三类可能各自走不同供应商，逐类合并候选列表——
    # 走 agnes 的类给 agnes 目录，走 infistar / lxmone 的类给各自预设目录。
    from core.config import MODEL_KINDS, uses_infistar, uses_lxmone

    if any(uses_infistar(k) or uses_lxmone(k) for k in MODEL_KINDS):
        from core.config import (
            INFISTAR_MODEL_PRESETS,
            LXMONE_MODEL_PRESETS,
            get_infistar_settings,
            get_lxmone_settings,
        )

        infistar_configured = get_infistar_settings().models or {}
        lxmone_configured = get_lxmone_settings().models or {}
        agnes_grouped = None
        grouped: dict = {}
        for kind in MODEL_KINDS:
            if uses_infistar(kind):
                items = list(INFISTAR_MODEL_PRESETS.get(kind, []))
                current = (infistar_configured.get(kind) or "").strip()
                if current and current not in items:
                    items.insert(0, current)
                grouped[kind] = items
            elif uses_lxmone(kind):
                items = list(LXMONE_MODEL_PRESETS.get(kind, []))
                current = (lxmone_configured.get(kind) or "").strip()
                if current and current not in items:
                    items.insert(0, current)
                grouped[kind] = items
            else:
                if agnes_grouped is None:
                    # 混合模式的兼容入参可能是第三方 Key，不能用于查 Agnes 目录。
                    agnes_grouped = _fetch_agnes_models(next(iter(get_api_keys()), ""))
                grouped[kind] = agnes_grouped.get(kind) or list(_FALLBACK[kind])
        return grouped
    return _fetch_agnes_models(api_key)


def _fetch_agnes_models(api_key: str = "") -> dict:
    """只用 Agnes Key 拉取 Agnes 目录，不依赖文本供应商的选择。"""
    if not api_key:
        return dict(_FALLBACK)
    try:
        endpoint = f"{get_api_root_for_key(api_key)}/v1/models?all=true"
        resp = requests.get(
            endpoint,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=REQUEST_TIMEOUT,
        )
        if resp.status_code != 200:
            logger.warning(
                "[AgnesModels] /v1/models returned HTTP %s, using fallback",
                resp.status_code,
            )
            return dict(_FALLBACK)
        data = resp.json()
        grouped = {"text": [], "image": [], "video": []}
        for item in data.get("data", []):
            mid = item.get("id")
            # 剔除已公告下线（如 2.5 Flash）与非 Chat 兼容（sys1 决策模型）的 ID，
            # 避免用户在「文本模型」下拉里选中后必然失败
            if not mid or mid in DEPRECATED_MODELS or mid in NON_CHAT_MODELS:
                continue
            grouped[_classify(mid)].append(mid)
        # 任一分类为空则补回默认，避免 UI 空下拉
        for k, default in _FALLBACK.items():
            if not grouped[k]:
                grouped[k] = list(default)
        # 确保各分类的默认模型始终在可选列表内（如服务端未返回时也能选择）
        _defaults = {
            "text": DEFAULT_TEXT_MODEL,
            "image": DEFAULT_IMAGE_MODEL,
            "video": DEFAULT_VIDEO_MODEL,
        }
        for k, d in _defaults.items():
            if d not in grouped[k]:
                grouped[k].append(d)
        # 灰度中的文本模型不依赖上游目录下发（未进灰度的 Key 查不到它），
        # 始终补进文本可选列表，由前端标注「灰度中」。
        for mid in GREY_RELEASE_TEXT_MODELS:
            if mid not in grouped["text"]:
                grouped["text"].append(mid)
        return grouped
    except Exception as e:  # noqa: BLE001
        logger.warning("[AgnesModels] fetch failed (%s), using fallback", e)
        return dict(_FALLBACK)
