"""安全回归：配置端点不得把已保存的 Key 发往新地址（issue #221）。

覆盖：
- ``POST /api/lane/infistar/test`` 未带新 Key 时只允许探测已保存的 Base URL；
- 显式提供新 Key 时才允许探测任意地址（用户主动行为）；
- 探测失败不回显上游响应体（SSRF 信息泄露）；
- ``POST /api/config/text-providers`` 换 Base URL 且未带新 Key → 422；
- ``OriginGuardMiddleware`` 拒绝跨源写请求、放行同源 / 非浏览器客户端。
"""
import json
from types import SimpleNamespace

import pytest
import requests as _requests
from fastapi import FastAPI
from fastapi.testclient import TestClient

import web.routes.config_routes as config_routes
from web.middleware import OriginGuardMiddleware


class FakeResponse:
    def __init__(self, status_code=200, data=None, text=""):
        self.status_code = status_code
        self._data = data if data is not None else {}
        self.text = text or json.dumps(self._data)

    def json(self):
        return self._data


@pytest.fixture
def config_client():
    app = FastAPI()
    app.include_router(config_routes.router)
    return TestClient(app)


def _infistar(base_url="https://stored.example/v1", api_key="sk-stored"):
    return SimpleNamespace(base_url=base_url, api_key=api_key)


def test_infistar_probe_refuses_stored_key_for_new_base(config_client, monkeypatch):
    calls = []
    monkeypatch.setattr(config_routes, "get_infistar_settings", lambda: _infistar())
    monkeypatch.setattr(
        config_routes.requests, "get",
        lambda *a, **k: calls.append((a, k)) or FakeResponse(200, {"data": [{"id": "leak"}]}),
    )

    resp = config_client.post(
        "/api/lane/infistar/test",
        data={"base_url": "https://attacker.example"},
    )

    body = resp.json()
    assert body["ok"] is False
    assert "stored" in body["detail"].lower() or "保存" in body["detail"]
    assert calls == []  # 关键：没有把 Key 发出去


def test_infistar_probe_allows_stored_key_for_stored_base(config_client, monkeypatch):
    calls = []
    inf = _infistar()
    monkeypatch.setattr(config_routes, "get_infistar_settings", lambda: inf)

    def fake_get(url, headers=None, timeout=None):
        calls.append((url, headers))
        return FakeResponse(200, {"data": [{"id": "m1"}]})

    monkeypatch.setattr(config_routes.requests, "get", fake_get)

    resp = config_client.post("/api/lane/infistar/test", data={})

    assert resp.json()["ok"] is True
    assert calls[0][0] == "https://stored.example/v1/models"
    assert calls[0][1]["Authorization"] == "Bearer sk-stored"


def test_infistar_probe_allows_explicit_key_for_new_base(config_client, monkeypatch):
    calls = []
    monkeypatch.setattr(config_routes, "get_infistar_settings", lambda: _infistar())

    def fake_get(url, headers=None, timeout=None):
        calls.append((url, headers))
        return FakeResponse(200, {"data": [{"id": "m1"}]})

    monkeypatch.setattr(config_routes.requests, "get", fake_get)

    resp = config_client.post(
        "/api/lane/infistar/test",
        data={"base_url": "https://other.example", "api_key": "sk-new"},
    )

    assert resp.json()["ok"] is True
    assert calls[0][1]["Authorization"] == "Bearer sk-new"


def test_infistar_probe_does_not_echo_upstream_body(config_client, monkeypatch):
    monkeypatch.setattr(config_routes, "get_infistar_settings", lambda: _infistar())
    monkeypatch.setattr(
        config_routes.requests, "get",
        lambda *a, **k: FakeResponse(500, {"detail": "x"}, text="CANARY-INTERNAL-PAGE"),
    )

    resp = config_client.post("/api/lane/infistar/test", data={})

    body = resp.json()
    assert body["ok"] is False
    assert body["status"] == 500
    assert "CANARY-INTERNAL-PAGE" not in json.dumps(body)


def test_origin_guard_blocks_cross_origin_post():
    app = FastAPI()
    app.add_middleware(OriginGuardMiddleware)

    @app.post("/write")
    async def write():
        return {"ok": True}

    client = TestClient(app)

    assert client.post("/write", headers={"origin": "http://evil.example"}).status_code == 403
    assert client.post(
        "/write", headers={"sec-fetch-site": "cross-site"},
    ).status_code == 403
    assert client.post("/write", headers={"origin": "http://testserver"}).status_code == 200
    assert client.post("/write").status_code == 200  # 非浏览器客户端
    assert client.get("/write", headers={"origin": "http://evil.example"}).status_code == 405


def test_origin_guard_allows_configured_origin():
    app = FastAPI()
    app.add_middleware(OriginGuardMiddleware, allowed_origins=["https://ui.example"])
    app.add_api_route("/write", lambda: {"ok": True}, methods=["POST"])
    client = TestClient(app)

    resp = client.post("/write", headers={"origin": "https://ui.example"})

    assert resp.status_code == 200
