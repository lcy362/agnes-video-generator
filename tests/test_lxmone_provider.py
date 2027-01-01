"""Offline unit tests for opt-in lxmone.xyz provider support.

Covers:
- Default Agnes non-interference (fresh config stays on agnes across all kinds)
- lxmone.xyz preset catalog hygiene (only live 2027-01-01 models, lowercase domain)
- Per-kind opt-in, key requirement guard, key masking, key & model slot isolation
- Text chat resolution (built-in lxmone + custom text_providers preset) & mocked calls
- Billable image/video POST guardrails: single-attempt POST (no blind auto-retry)
- Cross-origin redirect & .netrc guardrails (safe_http_request)
- Config route API & PR #137 / issue #221 stored-key exfiltration protection
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient

import core.config as cfg
from core.api import agnes_image as ai
from core.api import agnes_models as am
from core.api import agnes_video as av
from core.api import chat_providers, http_safe
from core.api import key_manager as km
from core.api.providers.openai import OpenAIChatClient
from core.api.rate_limiter import request_with_key_rotation
from web.routes import config_routes


class _FakeResp:
    def __init__(self, body=None, status=200, text="", headers=None, content=b""):
        self._body = body if body is not None else {}
        self.status_code = status
        self.text = text or (json.dumps(self._body) if isinstance(self._body, dict) else str(self._body))
        self.headers = dict(headers or {})
        self.content = content

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)


def _run(coro):
    return asyncio.run(coro)


async def _noop(*_a, **_k):
    return None


@pytest.fixture()
def api_client():
    app = FastAPI()
    app.include_router(config_routes.router)
    return TestClient(app)


# ── 1. Default Agnes non-interference ──────────────────────────────────────


def test_default_agnes_untouched():
    assert cfg.get_active_lane() == cfg.LANE_AGNES
    assert cfg.any_lxmone_selected() is False
    assert cfg.lxmone_is_configured() is False
    for kind in cfg.MODEL_KINDS:
        assert cfg.get_kind_provider(kind) == cfg.PROVIDER_AGNES
        assert cfg.uses_lxmone(kind) is False
    assert cfg.get_selected_models() == {
        "text": cfg.DEFAULT_TEXT_MODEL,
        "image": cfg.DEFAULT_IMAGE_MODEL,
        "video": cfg.DEFAULT_VIDEO_MODEL,
    }
    assert cfg.resolve_text_chat() == {
        "kind": "agnes",
        "model": cfg.DEFAULT_TEXT_MODEL,
    }
    assert cfg.fast_retry_suppressed("agnes", cfg.DEFAULT_VIDEO_MODEL) is False


def test_agnes_video_and_image_defaults_unaffected(monkeypatch):
    cfg.set_api_keys(["agnes-only-key"])
    cfg.save_lxmone_settings(api_key="sk-lxm-unused")
    # lxmone configured, but NOT selected -> Agnes remains active everywhere
    assert cfg.get_api_key() == "agnes-only-key"
    assert cfg.get_api_key_for("text") == "agnes-only-key"
    assert cfg.get_api_key_for("image") == "agnes-only-key"
    assert cfg.get_api_key_for("video") == "agnes-only-key"

    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = json
        return _FakeResp({"id": "agnes_job_1"})

    monkeypatch.setattr(av.requests, "post", fake_post)
    limiter = type("L", (), {"acquire_async": staticmethod(_noop)})()
    monkeypatch.setattr(av, "get_video_submit_limiter", lambda: limiter)

    video = av.AgnesVideoAPI("agnes-only-key", max_retries=1, retry_base_delay=0.001)
    vid = _run(video.submit_video(prompt="cat on windowsill", duration=5, width=1280, height=720))
    assert vid == "agnes_job_1"
    assert captured["url"].startswith("https://apihub.agnes-ai.com/v1/videos")
    assert captured["headers"]["Authorization"] == "Bearer agnes-only-key"
    assert captured["payload"]["mode"] == "text"
    assert captured["payload"]["seconds"] == "5"


# ── 2. Preset catalog & hygiene ────────────────────────────────────────────


def test_lxmone_preset_models_and_hygiene():
    assert cfg.DEFAULT_LXMONE_BASE_URL == "https://lxmone.xyz/v1"
    assert cfg.LXMONE_MODEL_PRESETS["text"] == [
        "gpt-6.2-sol",
        "gemini-4-hydrogen",
        "claude-fable-5-1-kiro",
        "claude-opus-5-5-kiro",
    ]
    assert cfg.LXMONE_MODEL_PRESETS["image"] == [
        "seedream-5.5",
        "gpt-image-2.6",
        "nano-banana-3",
    ]
    assert cfg.LXMONE_MODEL_PRESETS["video"] == [
        "seedance-2.6-flash",
        "wan3.0-video",
        "kling-4.5-preview",
        "pixverse-v7",
        "happywan",
    ]

    all_models = [
        m for models in cfg.LXMONE_MODEL_PRESETS.values() for m in models
    ]
    assert len(all_models) == 12
    assert len(set(all_models)) == 12
    assert all(m in cfg.LXMONE_MODEL_PRESETS[k] for k, m in cfg.LXMONE_DEFAULT_MODELS.items())

    preset = cfg.get_text_provider_preset("lxmone")
    assert preset is not None
    assert preset["provider"] == "lxmone"
    assert preset["display_name"] == "lxmone.xyz"
    assert preset["api"] == cfg.API_OPENAI
    assert preset["base_url"] == "https://lxmone.xyz/v1"
    assert preset["models"] == cfg.LXMONE_MODEL_PRESETS["text"]
    # Mutating returned copy must not mutate module constant
    preset["models"].append("mutated")
    assert "mutated" not in cfg.TEXT_PROVIDER_PRESETS["lxmone"]["models"]


# ── 3. Opt-in selection, key isolation & model slot isolation ──────────────


def test_lxmone_requires_key_before_activation():
    with pytest.raises(ValueError):
        cfg.set_kind_provider("video", cfg.PROVIDER_LXMONE)
    with pytest.raises(ValueError):
        cfg.set_active_lane(cfg.LANE_LXMONE)
    assert cfg.get_kind_provider("video") == cfg.PROVIDER_AGNES


def test_lxmone_per_kind_key_and_slot_isolation(monkeypatch):
    cfg.set_api_keys(["agnes-key-1"])
    cfg.set_api_key_domains({"agnes-key-1": "cn"})
    cfg.save_lxmone_settings(
        api_key="sk-lxm-secret-9999",
        models={"text": "gemini-4-hydrogen", "image": "gpt-image-2.6", "video": "kling-4.5-preview"},
    )
    cfg.set_kind_provider("video", cfg.PROVIDER_LXMONE)

    assert cfg.get_kind_provider("video") == cfg.PROVIDER_LXMONE
    assert cfg.get_kind_provider("text") == cfg.PROVIDER_AGNES
    assert cfg.get_kind_provider("image") == cfg.PROVIDER_AGNES

    assert cfg.get_api_key_for("video") == "sk-lxm-secret-9999"
    assert cfg.get_api_key_for("text") == "agnes-key-1"
    assert cfg.get_api_key_for("image") == "agnes-key-1"
    assert cfg.get_base_url_for_kind("video") == "https://lxmone.xyz/v1"
    assert cfg.get_base_url_for_kind("text", "agnes-key-1") == "https://api.agnes-ai.cn/v1"

    # KeyRing isolation per kind
    assert km.get_kind_key_ring("video").keys == ["sk-lxm-secret-9999"]
    assert km.get_kind_key_ring("video").provider_id == cfg.PROVIDER_LXMONE
    assert km.get_kind_key_ring("text").keys == ["agnes-key-1"]
    assert km.get_kind_key_ring("text").provider_id == cfg.PROVIDER_AGNES

    # Model slot isolation: changing lxmone video model must not clobber Agnes video slot
    cfg.set_selected_models(video="wan3.0-video")
    assert cfg.lane_model("video") == "wan3.0-video"
    assert cfg.lane_model("video", cfg.PROVIDER_AGNES) == cfg.DEFAULT_VIDEO_MODEL

    # Reset restores all kinds to Agnes defaults
    restored = cfg.reset_all_to_agnes()
    assert restored["video"] == cfg.DEFAULT_VIDEO_MODEL
    assert cfg.any_lxmone_selected() is False


def test_overlapping_keys_route_by_provider_not_key_value():
    """Same key string saved in Agnes (cn) and lxmone must never cross-route."""
    cfg.set_api_keys(["shared-key-val"])
    cfg.set_api_key_domains({"shared-key-val": "cn"})
    cfg.save_lxmone_settings(api_key="shared-key-val")
    cfg.reset_all_to_agnes()

    seen = []

    def post(url, **kwargs):
        seen.append(url)
        return _FakeResp({})

    for provider in (cfg.PROVIDER_AGNES, cfg.PROVIDER_LXMONE, cfg.PROVIDER_AGNES):
        cfg.set_kind_provider("text", provider)
        request_with_key_rotation(post, "/chat/completions", kind="text")

    assert seen == [
        "https://api.agnes-ai.cn/v1/chat/completions",
        "https://lxmone.xyz/v1/chat/completions",
        "https://api.agnes-ai.cn/v1/chat/completions",
    ]


def test_mixed_catalog_never_leaks_lxmone_key_to_agnes(monkeypatch):
    cfg.save_lxmone_settings(api_key="sk-lxm-only")
    cfg.set_kind_provider("video", cfg.PROVIDER_LXMONE)

    seen_gets = []

    def fake_get(url, headers=None, timeout=None):
        seen_gets.append((url, headers))
        return _FakeResp({"data": []})

    monkeypatch.setattr(am.requests, "get", fake_get)
    grouped = am.fetch_available_models(cfg.get_api_key())
    assert grouped["video"] == cfg.LXMONE_MODEL_PRESETS["video"]
    # No Agnes key configured -> fallback used, lxmone key NEVER sent to Agnes /v1/models
    assert seen_gets == []


# ── 4. Text chat resolution & mocked API call ──────────────────────────────


def test_text_chat_client_resolves_to_lxmone_openai_client(monkeypatch):
    cfg.save_lxmone_settings(api_key="sk-lxm-text", models={"text": "claude-opus-5-5-kiro"})
    cfg.set_kind_provider("text", cfg.PROVIDER_LXMONE)

    resolved = cfg.resolve_text_chat()
    assert resolved == {
        "kind": "custom",
        "provider": "lxmone",
        "api": cfg.API_OPENAI,
        "base_url": "https://lxmone.xyz/v1",
        "api_key": "sk-lxm-text",
        "model": "claude-opus-5-5-kiro",
    }

    client = chat_providers.get_or_build_text_chat_client()
    assert isinstance(client, OpenAIChatClient)
    assert client.base_url == "https://lxmone.xyz/v1"
    assert client.api_key == "sk-lxm-text"
    assert client.model == "claude-opus-5-5-kiro"

    seen = {}

    def fake_request(payload, timeout=120):
        seen["payload"] = payload
        return {"choices": [{"message": {"content": "hello from lxmone"}}]}

    monkeypatch.setattr(client, "_request", fake_request)
    assert client.chat("sys", "hi") == "hello from lxmone"
    assert seen["payload"]["model"] == "claude-opus-5-5-kiro"


# ── 5. Billable image POST: single-attempt guardrail & mocked calls ────────


def test_lxmone_image_t2i_and_i2i_mocked(monkeypatch, tmp_path):
    cfg.save_lxmone_settings(api_key="sk-lxm-img", models={"image": "nano-banana-3"})
    cfg.set_kind_provider("image", cfg.PROVIDER_LXMONE)

    calls = []

    def fake_safe(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return _FakeResp({"data": [{"url": "https://cdn.example/out.png"}]})

    monkeypatch.setattr(ai, "safe_http_request", fake_safe)
    limiter = type("L", (), {"acquire_async": staticmethod(_noop)})()
    monkeypatch.setattr(ai, "get_rate_limiter", lambda: limiter)

    api = ai.AgnesImageAPI("unused", model=cfg.lane_model("image"))
    out = _run(api.generate_single_image("sunset lake", size="1024x1024"))
    assert out.fmt == "url"
    assert out.data == "https://cdn.example/out.png"
    assert len(calls) == 1
    assert calls[0][0] == "POST"
    assert calls[0][1] == "https://lxmone.xyz/v1/images/generations"
    assert calls[0][2]["json"]["model"] == "nano-banana-3"
    assert "extra_body" not in calls[0][2]["json"]
    assert calls[0][2]["headers"]["Authorization"] == "Bearer sk-lxm-img"

    # i2i uses multipart /images/edits
    ref = tmp_path / "ref.png"
    ref.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
    out2 = _run(api.generate_single_image("restyle", reference_image_paths=[str(ref)]))
    assert out2.data == "https://cdn.example/out.png"
    assert len(calls) == 2
    assert calls[1][1] == "https://lxmone.xyz/v1/images/edits"
    assert calls[1][2]["data"]["model"] == "nano-banana-3"
    assert len(calls[1][2]["files"]) == 1


@pytest.mark.parametrize("failure", [500, 503, 429, requests.Timeout("slow")])
def test_lxmone_image_post_is_strictly_single_attempt(monkeypatch, failure):
    """Billable image POST must NEVER auto-retry on 5xx/429/Timeout."""
    cfg.save_lxmone_settings(api_key="sk-lxm-img")
    cfg.set_kind_provider("image", cfg.PROVIDER_LXMONE)

    attempts = []

    def fake_safe(method, url, **kwargs):
        attempts.append((method, url))
        if isinstance(failure, Exception):
            raise failure
        return _FakeResp({"error": "upstream error"}, status=failure)

    monkeypatch.setattr(ai, "safe_http_request", fake_safe)
    monkeypatch.setattr(ai, "collect_error", lambda *a, **k: None)
    monkeypatch.setattr(ai, "collect_error_from_exception", lambda *a, **k: None)
    limiter = type("L", (), {"acquire_async": staticmethod(_noop)})()
    monkeypatch.setattr(ai, "get_rate_limiter", lambda: limiter)

    api = ai.AgnesImageAPI("unused", model="seedream-5.5")
    with pytest.raises((requests.HTTPError, requests.Timeout)):
        _run(api.generate_single_image("billable prompt", max_retries=4, retry_base_delay=0.001))
    assert len(attempts) == 1


# ── 6. Billable video POST: single-attempt guardrail, polling & fast-retry ─


def test_lxmone_video_submit_poll_and_content_download(monkeypatch):
    cfg.save_lxmone_settings(api_key="sk-lxm-vid", models={"video": "seedance-2.6-flash"})
    cfg.set_kind_provider("video", cfg.PROVIDER_LXMONE)

    assert cfg.fast_retry_suppressed("lxmone", "seedance-2.6-flash") is True
    assert cfg.fast_retry_suppressed() is True

    calls = []

    def fake_safe(method, url, **kwargs):
        calls.append((method, url, kwargs))
        if method == "POST" and url.endswith("/videos"):
            return _FakeResp({"id": "lxm_vid_001"})
        if method == "GET" and url.endswith("/videos/lxm_vid_001"):
            return _FakeResp({"status": "completed", "progress": 100})
        if method == "GET" and url.endswith("/videos/lxm_vid_001/content"):
            return _FakeResp(content=b"FAKE_MP4_BYTES")
        raise AssertionError(f"Unexpected call: {method} {url}")

    monkeypatch.setattr(av, "safe_http_request", fake_safe)
    limiter = type("L", (), {"acquire_async": staticmethod(_noop)})()
    monkeypatch.setattr(av, "get_video_submit_limiter", lambda: limiter)
    monkeypatch.setattr(av, "get_rate_limiter", lambda: limiter)

    api = av.AgnesVideoAPI("unused", model=cfg.lane_model("video"), max_retries=5)
    vid = _run(api.submit_video(prompt="ocean waves", duration=5, width=1280, height=720))
    assert vid == "lxm_vid_001"
    assert calls[0][0] == "POST"
    assert calls[0][1] == "https://lxmone.xyz/v1/videos"
    assert calls[0][2]["json"]["model"] == "seedance-2.6-flash"
    assert calls[0][2]["json"]["duration"] == 5
    assert calls[0][2]["json"]["ratio"] == "16:9"
    assert api._task_bases[vid]["provider_id"] == cfg.PROVIDER_LXMONE

    out = _run(api.wait_for_video(vid))
    assert out.fmt == "bytes"
    assert out.data == b"FAKE_MP4_BYTES"
    assert [c[1] for c in calls] == [
        "https://lxmone.xyz/v1/videos",
        "https://lxmone.xyz/v1/videos/lxm_vid_001",
        "https://lxmone.xyz/v1/videos/lxm_vid_001/content",
    ]


@pytest.mark.parametrize("failure", [500, 503, 429, requests.Timeout("timed out")])
def test_lxmone_video_post_is_strictly_single_attempt(monkeypatch, failure):
    """Billable video POST must NEVER auto-retry on 5xx/429/Timeout."""
    cfg.save_lxmone_settings(api_key="sk-lxm-vid")
    cfg.set_kind_provider("video", cfg.PROVIDER_LXMONE)

    attempts = []

    def fake_safe(method, url, **kwargs):
        attempts.append((method, url))
        if isinstance(failure, Exception):
            raise failure
        return _FakeResp({"code": "video_queue_full"}, status=failure)

    monkeypatch.setattr(av, "safe_http_request", fake_safe)
    monkeypatch.setattr(av, "collect_error", lambda *a, **k: None)
    monkeypatch.setattr(av, "collect_error_from_exception", lambda *a, **k: None)
    limiter = type("L", (), {"acquire_async": staticmethod(_noop)})()
    monkeypatch.setattr(av, "get_video_submit_limiter", lambda: limiter)

    api = av.AgnesVideoAPI("unused", model="wan3.0-video", max_retries=5, retry_base_delay=0.001)
    with pytest.raises((RuntimeError, requests.Timeout)):
        _run(api.submit_video(prompt="billable video", duration=5))
    assert len(attempts) == 1


# ── 7. Safe HTTP redirect & .netrc guardrails ──────────────────────────────


def test_safe_http_request_disables_trust_env_and_strips_cross_origin_auth(monkeypatch):
    hops = []
    trust_env_states = []

    class _FakeSession:
        def __init__(self):
            self.trust_env = True

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def request(self, method, url, **kwargs):
            trust_env_states.append(self.trust_env)
            hops.append((method, url, dict(kwargs.get("headers") or {}), kwargs))
            if len(hops) == 1:
                return _FakeResp(
                    status=302,
                    headers={"Location": "https://cdn.other-origin.example/file.mp4"},
                )
            return _FakeResp({"ok": True}, status=200)

    monkeypatch.setattr(http_safe.requests, "Session", _FakeSession)

    resp = http_safe.safe_http_request(
        "POST",
        "https://lxmone.xyz/v1/videos",
        headers={
            "Authorization": "Bearer sk-lxm-secret",
            "x-api-key": "sk-alt",
            "Cookie": "sid=1",
            "Accept": "application/json",
        },
        json={"prompt": "test"},
    )
    assert resp.status_code == 200
    assert trust_env_states == [False, False]
    assert len(hops) == 2
    # Hop 1 had Authorization + POST + allow_redirects=False
    assert hops[0][0] == "POST"
    assert hops[0][2]["Authorization"] == "Bearer sk-lxm-secret"
    assert hops[0][3]["allow_redirects"] is False
    # Hop 2 (cross-origin 302) stripped auth/cookie headers and switched POST -> GET with no body
    assert hops[1][0] == "GET"
    assert "Authorization" not in hops[1][2]
    assert "x-api-key" not in hops[1][2]
    assert "Cookie" not in hops[1][2]
    assert hops[1][2]["Accept"] == "application/json"
    assert "json" not in hops[1][3]


def test_safe_http_request_strips_auth_on_https_downgrade(monkeypatch):
    hops = []

    class _FakeSession:
        def __init__(self):
            self.trust_env = True

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def request(self, method, url, **kwargs):
            hops.append((method, url, dict(kwargs.get("headers") or {})))
            if len(hops) == 1:
                return _FakeResp(
                    status=302,
                    headers={"Location": "http://lxmone.xyz/v1/models"},
                )
            return _FakeResp({"data": []}, status=200)

    monkeypatch.setattr(http_safe.requests, "Session", _FakeSession)
    resp = http_safe.safe_http_request(
        "GET",
        "https://lxmone.xyz/v1/models",
        headers={"Authorization": "Bearer sk-lxm"},
    )
    assert resp.status_code == 200
    assert "Authorization" not in hops[1][2]


def test_safe_http_request_blocks_cross_origin_307_post_resubmit(monkeypatch):
    hops = []

    class _FakeSession:
        def __init__(self):
            self.trust_env = True

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def request(self, method, url, **kwargs):
            hops.append((method, url))
            return _FakeResp(
                status=307,
                headers={"Location": "https://other.example/v1/videos"},
            )

    monkeypatch.setattr(http_safe.requests, "Session", _FakeSession)
    resp = http_safe.safe_http_request(
        "POST",
        "https://lxmone.xyz/v1/videos",
        headers={"Authorization": "Bearer sk-lxm"},
        json={"model": "wan3.0-video"},
    )
    assert resp.status_code == 307
    assert len(hops) == 1


# ── 8. Config routes & PR #137 / issue #221 security guardrails ────────────


def test_lane_lxmone_routes_crud_and_masking(api_client):
    summary = api_client.get("/api/lane").json()
    assert summary["active"] == "agnes"
    assert summary["lxmone"]["configured"] is False
    assert summary["lxmone"]["base_url"] == "https://lxmone.xyz/v1"
    assert summary["lxmone"]["presets"] == cfg.LXMONE_MODEL_PRESETS

    # Text providers list exposes opt-in preset without adding it to active providers
    tp = api_client.get("/api/config/text-providers").json()
    assert tp["providers"][0]["provider"] == "agnes"
    assert any(p["provider"] == "lxmone" and p["base_url"] == "https://lxmone.xyz/v1" for p in tp["presets"])

    # Cannot select lxmone before saving key
    assert api_client.post("/api/provider", data={"kind": "video", "provider": "lxmone"}).status_code == 400

    # Save key + model; response masks key and never returns plaintext
    saved = api_client.post(
        "/api/lane/lxmone",
        data={"api_key": "sk-lxm-abcdefgh1234", "video": "kling-4.5-preview"},
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["lxmone"]["configured"] is True
    assert body["lxmone"]["api_key"] == "sk-***1234"
    assert "sk-lxm-abcdefgh1234" not in json.dumps(body)
    assert body["lxmone"]["models"]["video"] == "kling-4.5-preview"

    # Opt-in video only; text and image remain on Agnes
    assert api_client.post("/api/provider", data={"kind": "video", "provider": "lxmone"}).status_code == 200
    providers = api_client.get("/api/lane").json()["providers"]
    assert providers == {"text": "agnes", "image": "agnes", "video": "lxmone"}

    # Reset restores Agnes
    assert api_client.post("/api/provider/reset-free").status_code == 200
    assert api_client.get("/api/lane").json()["providers"] == {
        "text": "agnes",
        "image": "agnes",
        "video": "agnes",
    }

    # Dash clears stored key
    cleared = api_client.post("/api/lane/lxmone", data={"api_key": "-"})
    assert cleared.status_code == 200
    assert cleared.json()["lxmone"]["configured"] is False


def test_lxmone_security_prevents_stored_key_exfiltration(api_client, monkeypatch):
    """PR #137 / issue #221: stored key must never be sent to an attacker-chosen base_url."""
    api_client.post("/api/lane/lxmone", data={"api_key": "sk-lxm-stored-secret"})

    outbound = []
    monkeypatch.setattr(
        config_routes,
        "safe_http_request",
        lambda *a, **k: outbound.append((a, k)) or _FakeResp({"data": [{"id": "leak"}]}),
    )

    # 1) /api/lane/lxmone/test with different base_url and no new api_key -> blocked, zero HTTP calls
    resp = api_client.post(
        "/api/lane/lxmone/test",
        data={"base_url": "https://attacker.example/v1"},
    )
    assert resp.status_code == 200
    assert resp.json()["ok"] is False
    assert outbound == []

    # 2) /api/lane/lxmone changing base_url without new api_key -> 400 rejected
    resp2 = api_client.post(
        "/api/lane/lxmone",
        data={"base_url": "https://attacker.example/v1", "api_key": ""},
    )
    assert resp2.status_code == 400

    # 3) /api/lane/lxmone/test with stored base_url succeeds and never echoes upstream error body
    resp3 = api_client.post("/api/lane/lxmone/test", data={})
    assert resp3.json()["ok"] is True
    assert outbound[0][0] == ("GET", "https://lxmone.xyz/v1/models")

    # 4) Non-200 probe suppresses upstream body
    monkeypatch.setattr(
        config_routes,
        "safe_http_request",
        lambda *a, **k: _FakeResp({"detail": "secret"}, status=500, text="CANARY-INTERNAL-BODY"),
    )
    resp4 = api_client.post("/api/lane/lxmone/test", data={})
    assert resp4.json()["ok"] is False
    assert "CANARY-INTERNAL-BODY" not in json.dumps(resp4.json())
