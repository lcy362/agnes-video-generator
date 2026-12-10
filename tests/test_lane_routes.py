"""v8.4 档位路由测试：/api/lane 与 /api/lane/activate。

不触网：只验证配置读写与守卫（切付费档前必须有 Key），
以及 Key 掩码（明文绝不下发前端）。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tempfile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import core.config as cfg
from web.routes import config_routes


@pytest.fixture()
def client(monkeypatch):
    tmp = tempfile.mkdtemp()
    monkeypatch.setattr(cfg, "CONFIG_DIR", tmp)
    monkeypatch.setattr(cfg, "CONFIG_FILE", os.path.join(tmp, "config.json"))
    monkeypatch.delenv("AGNES_API_KEY", raising=False)
    from core.api import key_manager as km

    monkeypatch.setattr(km, "get_api_keys", cfg.get_api_keys)
    monkeypatch.setattr(km, "_instance", None)
    app = FastAPI()
    app.include_router(config_routes.router)
    yield TestClient(app)
    km.reset_key_ring()


def test_default_lane_is_free(client):
    data = client.get("/api/lane").json()
    assert data["active"] == "agnes"
    assert data["agnes"]["paid"] is False
    assert data["infistar"]["paid"] is True
    assert data["infistar"]["configured"] is False


def test_select_paid_provider_requires_key(client):
    """未配 Key 时，任何一类都不能切到 Infistar。"""
    resp = client.post("/api/provider", data={"kind": "video", "provider": "infistar"})
    assert resp.status_code == 400
    assert client.get("/api/lane").json()["providers"]["video"] == "agnes"


def test_save_then_select_paid_provider(client):
    resp = client.post(
        "/api/lane/infistar",
        data={"api_key": "sk-infistar-abcdefgh", "video": "jimeng-video-3.0"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["infistar"]["configured"] is True
    # 明文 Key 绝不下发：只给掩码
    assert body["infistar"]["api_key"] == "sk-***efgh"
    assert body["infistar"]["models"]["video"] == "jimeng-video-3.0"

    # 只让视频走付费，文本/图像保持免费
    resp = client.post("/api/provider", data={"kind": "video", "provider": "infistar"})
    assert resp.status_code == 200
    providers = client.get("/api/lane").json()["providers"]
    assert providers == {"text": "agnes", "image": "agnes", "video": "infistar"}

    # 一键切回免费
    assert client.post("/api/provider/reset-free").status_code == 200
    assert client.get("/api/lane").json()["providers"] == {
        "text": "agnes", "image": "agnes", "video": "agnes",
    }


def test_invalid_kind_rejected(client):
    assert client.post("/api/provider", data={"kind": "audio", "provider": "infistar"}).status_code == 400


def test_save_rejects_non_http_base_url(client):
    resp = client.post(
        "/api/lane/infistar",
        data={"api_key": "sk-x-1234567890", "base_url": "ftp://example.com"},
    )
    assert resp.status_code == 400


def test_empty_key_keeps_existing(client):
    client.post("/api/lane/infistar", data={"api_key": "sk-keep-1234567890"})
    # 掩码回显场景：前端不会重传明文，空串表示「不修改」
    resp = client.post("/api/lane/infistar", data={"api_key": "", "base_url": "https://infistar.ai/v1"})
    assert resp.status_code == 200
    assert resp.json()["infistar"]["configured"] is True
    assert resp.json()["infistar"]["api_key"] == "sk-***7890"


def test_dash_clears_key(client):
    client.post("/api/lane/infistar", data={"api_key": "sk-clear-1234567890"})
    resp = client.post("/api/lane/infistar", data={"api_key": "-"})
    assert resp.json()["infistar"]["configured"] is False
