"""web.middleware — HTTP 请求级中间件（v7.0）。

承载两个中间件：

``LangContextMiddleware`` 把前端注入的
``X-Agnes-UI-Lang`` 头（或 ``Accept-Language`` 兜底）写入
``core.i18n_backend.current_lang`` ContextVar，供同请求生命周期内的
``HTTPException(detail=translate(...))`` 与短同步代码读取。

``OriginGuardMiddleware`` 拒绝跨源的状态变更请求（issue #221）：应用默认无
登录态，若浏览器里的第三方页面能对 ``http://127.0.0.1:8765`` 发 form POST，
就能改配置或借服务端把已保存的 Key 发往外部地址。这里按 ``Origin`` /
``Sec-Fetch-Site`` / ``Referer`` 做同源校验；不带这些头的非浏览器客户端
（curl、SDK、npx 启动器）保持可用。

**异步 Pipeline 不走这里**：任务在后台协程里跑，请求上下文早已切走，
Pipeline 通过 ``BaseTaskState.ui_language``（任务创建时落盘）拿到语言。
"""
from __future__ import annotations

import logging
from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from core.i18n_backend import (
    UI_LANG_HEADER,
    current_lang,
    normalize_lang,
    parse_accept_language,
)

logger = logging.getLogger(__name__)

__all__ = [
    "LangContextMiddleware",
    "OriginGuardMiddleware",
    "extract_request_lang",
]

_STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _origin_of(url: str) -> str:
    """把 URL / Origin 归一成 ``scheme://host[:port]``（小写、无尾斜杠）。"""
    try:
        parts = urlsplit((url or "").strip())
        port = parts.port
    except ValueError:
        return ""
    if not parts.scheme or not parts.netloc:
        return ""
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    if not host:
        return ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        host = f"{host}:{port}"
    return f"{scheme}://{host}"


class OriginGuardMiddleware(BaseHTTPMiddleware):
    """拒绝跨源的状态变更请求（CSRF 防线，默认对无 Origin 的客户端放行）。

    浏览器的跨站 form POST 会带 ``Origin``（现代浏览器另有
    ``Sec-Fetch-Site: cross-site``）。只要来源不属于「本请求的 Host」或显式
    白名单，就返回 403。非浏览器客户端（curl / python requests / npx 启动器）
    通常不带这些头，行为不变。

    反向代理改写 Host、或前后端分域部署时，用 ``AGNES_ALLOWED_ORIGINS``
    （逗号分隔）列出浏览器实际使用的源；``AGNES_CORS_ORIGINS`` 里的源同样放行。
    """

    def __init__(
        self, app: ASGIApp, allowed_origins: list[str] | tuple[str, ...] | None = None,
    ) -> None:
        super().__init__(app)
        self._allowed = {
            origin
            for origin in (_origin_of(o) for o in (allowed_origins or []))
            if origin
        }

    def _same_origin_candidates(self, request: Request) -> set[str]:
        host = (request.headers.get("host") or "").strip().lower()
        if not host:
            return set()
        # 反向代理可能终止 TLS：http/https 两种都视为本请求的同源候选。
        schemes = {"http", "https"}
        forwarded = (request.headers.get("x-forwarded-proto") or "").lower()
        if forwarded in schemes:
            schemes.add(forwarded)
        return {
            origin
            for origin in (_origin_of(f"{scheme}://{host}") for scheme in schemes)
            if origin
        }

    def _is_cross_origin(self, request: Request) -> bool:
        allowed = set(self._allowed) | self._same_origin_candidates(request)
        origin = (request.headers.get("origin") or "").strip()
        if origin:
            # "null"（sandbox iframe / file://）永远不放行写请求。
            return _origin_of(origin) not in allowed
        if (request.headers.get("sec-fetch-site") or "").strip().lower() == "cross-site":
            return True
        referer = (request.headers.get("referer") or "").strip()
        if referer:
            return _origin_of(referer) not in allowed
        return False

    async def dispatch(self, request: Request, call_next) -> Response:  # noqa: D401
        if request.method.upper() in _STATE_CHANGING_METHODS and self._is_cross_origin(request):
            logger.warning(
                "[Security] Blocked cross-origin %s %s (origin=%r, referer=%r, sec-fetch-site=%r)",
                request.method,
                request.url.path,
                request.headers.get("origin"),
                request.headers.get("referer"),
                request.headers.get("sec-fetch-site"),
            )
            return JSONResponse(
                {"detail": "Cross-origin state-changing request blocked"},
                status_code=403,
            )
        return await call_next(request)


def extract_request_lang(request: Request) -> str:
    """按优先级从请求里提取 UI 语言：自定义头 > ``Accept-Language`` > ``zh``。

    Args:
        request: Starlette/FastAPI 请求对象。

    Returns:
        归一化后的 2 字母语言代码，永远落在 ``SUPPORTED_UI_LANGS`` 内。
    """
    header_lang = request.headers.get(UI_LANG_HEADER)
    if header_lang:
        return normalize_lang(header_lang)
    return parse_accept_language(request.headers.get("accept-language"))


class LangContextMiddleware(BaseHTTPMiddleware):
    """把请求级 UI 语言写入 ContextVar，供同请求内的 ``translate()`` 读取。

    实现要点：
    - 使用 ``BaseHTTPMiddleware`` 而非纯 ASGI 中间件：本仓库已经在
      ``server.py`` 里以 ``add_middleware`` 形式挂 CORS，风格一致，
      且我们只需要在 dispatch 前后各做一次 ContextVar 读写；
    - ``finally`` 里 ``current_lang.reset(token)``：避免同一个协程池复用
      时残留上一个请求的语言（ContextVar 在 asyncio Task 边界自动隔离，
      但 Starlette 的 BaseHTTPMiddleware 会为每个请求起独立 Task，
      保险起见仍显式 reset）；
    - 不抛异常：语言解析失败一律回退默认 ``zh``，绝不让 i18n 缺陷把
      正常业务请求打断。
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next) -> Response:  # noqa: D401
        lang = extract_request_lang(request)
        token = current_lang.set(lang)
        try:
            return await call_next(request)
        finally:
            current_lang.reset(token)
