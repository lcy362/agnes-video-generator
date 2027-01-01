"""core.api.http_safe — Hardened HTTP request helper for third-party gateways.

Security & billing guardrails:
- Disables ``requests.Session.trust_env`` so ``.netrc`` credentials and ambient
  environment auth are never sent to remote origins.
- Handles HTTP redirects manually (``allow_redirects=False`` per hop) and strips
  ``Authorization``, ``x-api-key``, and ``Cookie`` headers on any cross-origin
  redirect (including scheme downgrades such as ``https`` -> ``http``).
- Never re-POSTs a billable request body across origins on 307/308 redirects.
- Rejects non-HTTP(S) redirect targets.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin, urlsplit

import requests

_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_SENSITIVE_HEADERS = frozenset({"authorization", "x-api-key", "cookie"})
_ALLOWED_SCHEMES = frozenset({"http", "https"})


def _url_origin(url: str) -> tuple[str, str, int]:
    """Return canonical ``(scheme, host, port)`` tuple for origin comparisons."""
    parsed = urlsplit(url)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    port = parsed.port
    if port is None:
        if scheme == "https":
            port = 443
        elif scheme == "http":
            port = 80
        else:
            port = 0
    return (scheme, host, port)


def _strip_sensitive_headers(headers: dict[str, str]) -> dict[str, str]:
    """Return a copy of ``headers`` with auth/cookie headers removed."""
    return {
        k: v
        for k, v in headers.items()
        if k.lower() not in _SENSITIVE_HEADERS
    }


def safe_http_request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    json: Any = None,
    data: Any = None,
    files: Any = None,
    timeout: Any = 60,
    max_redirects: int = 5,
) -> requests.Response:
    """Execute a single HTTP request with ``trust_env=False`` and safe redirects.

    No automatic retries are performed. On cross-origin redirects, sensitive
    headers (``Authorization``, ``x-api-key``, ``Cookie``) are stripped and
    ``.netrc`` is never consulted. Cross-origin 307/308 redirects for non-GET
    requests are not followed so billable POST bodies are never duplicated.

    Args:
        method: HTTP method (e.g. ``"GET"``, ``"POST"``).
        url: Target HTTP(S) URL.
        headers: Optional request headers dict.
        json: Optional JSON body.
        data: Optional form data body.
        files: Optional multipart files list/dict.
        timeout: Requests timeout scalar or ``(connect, read)`` tuple.
        max_redirects: Maximum redirect hops to follow (default 5).

    Returns:
        Final ``requests.Response``.

    Raises:
        ValueError: If target or redirect URL uses a non-HTTP(S) scheme.
        requests.TooManyRedirects: If redirects exceed ``max_redirects``.
    """
    current_method = method.upper()
    current_url = url
    current_headers = dict(headers or {})
    current_json = json
    current_data = data
    current_files = files

    if (urlsplit(current_url).scheme or "").lower() not in _ALLOWED_SCHEMES:
        raise ValueError("HTTP(S) URL required")

    with requests.Session() as session:
        # Never load credentials from ~/.netrc or ambient proxy/auth env vars.
        session.trust_env = False

        for _ in range(max_redirects + 1):
            kwargs: dict[str, Any] = {
                "headers": current_headers,
                "timeout": timeout,
                "allow_redirects": False,
            }
            if current_json is not None:
                kwargs["json"] = current_json
            if current_data is not None:
                kwargs["data"] = current_data
            if current_files is not None:
                kwargs["files"] = current_files

            resp = session.request(current_method, current_url, **kwargs)
            if resp.status_code not in _REDIRECT_STATUSES:
                return resp

            location = resp.headers.get("Location") or resp.headers.get("location")
            if not location:
                return resp

            next_url = urljoin(current_url, location)
            if (urlsplit(next_url).scheme or "").lower() not in _ALLOWED_SCHEMES:
                raise ValueError("Redirect to non-HTTP(S) scheme rejected")

            cross_origin = _url_origin(next_url) != _url_origin(current_url)
            if cross_origin:
                current_headers = _strip_sensitive_headers(current_headers)

            if resp.status_code in (307, 308):
                # Never blindly re-POST a billable payload across origins.
                if cross_origin and current_method not in ("GET", "HEAD"):
                    return resp
            elif resp.status_code in (301, 302, 303) and current_method not in ("GET", "HEAD"):
                # Standard HTTP 301/302/303 redirect converts POST to GET without body.
                current_method = "GET"
                current_json = None
                current_data = None
                current_files = None

            current_url = next_url

    raise requests.TooManyRedirects(f"Exceeded {max_redirects} redirects")
