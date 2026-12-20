"""Agnes Video 3.0 Preview 适配回归（issue #190）。

官方文档（2026-12-10）：
- 模型 ``agnes-video-3.0-preview`` 仅支持 ``mode="text"``；
- 分辨率只有 ``1080P``；
- 查询端点必须带 ``model_name=agnes-video-3.0-preview``。

覆盖：
- 能力表声明「仅文生视频 / 仅 1080P」；
- ``normalize_video_size`` 强制 1080P；
- 把首尾帧 / 参考素材传给仅文生视频的模型时，提交前被丢弃（不再换上游 400）；
- 简单视频创建时按能力表拒绝 keyframes / i2v；
- 轮询 URL 带上 ``model_name``。
"""
import json

import pytest
import requests as _requests
from fastapi import HTTPException

import core.api.agnes_video as av
from core.config import (
    VIDEO_MODEL_30_PREVIEW,
    VIDEO_MODEL_CAPABILITIES,
    VIDEO_MODEL_FLASH,
    is_v30_preview_model,
    normalize_video_size,
)
from tests.test_poll_key_binding import VID, CountingLimiter, FakeRing


def test_capabilities_text_only():
    caps = VIDEO_MODEL_CAPABILITIES[VIDEO_MODEL_30_PREVIEW]
    assert [m["id"] for m in caps["modes"]] == ["text"]
    assert caps["resolution"]["sizes"] == ["1080P"]
    assert caps["price"] == "paid"


def test_is_v30_preview_model():
    assert is_v30_preview_model(VIDEO_MODEL_30_PREVIEW)
    assert not is_v30_preview_model(VIDEO_MODEL_FLASH)


def test_normalize_size_forces_1080p():
    assert normalize_video_size("720P", VIDEO_MODEL_30_PREVIEW) == "1080P"
    assert normalize_video_size("", VIDEO_MODEL_30_PREVIEW) == "1080P"
    # 既有模型行为不变
    assert normalize_video_size("1080P", VIDEO_MODEL_FLASH) == "720P"


class FakeResponse:
    def __init__(self, status_code=200, data=None):
        self.status_code = status_code
        self._data = data if data is not None else {}
        self.text = json.dumps(self._data, ensure_ascii=False)

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise _requests.HTTPError(f"HTTP {self.status_code}")


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(av, "get_rate_limiter", lambda: CountingLimiter())
    monkeypatch.setattr(av, "collect_error", lambda *a, **k: None)
    monkeypatch.setattr(av, "collect_error_from_exception", lambda *a, **k: None)
    monkeypatch.setattr(av, "get_key_ring", lambda: FakeRing(("k1",)))
    return av.AgnesVideoAPI(
        api_key="k1",
        model=VIDEO_MODEL_30_PREVIEW,
        max_retries=1,
        retry_base_delay=0.001,
    )


async def test_submit_strips_keyframes_for_text_only_model(api, monkeypatch):
    captured = {}

    async def fake_submit(payload, mode_desc, progress_callback=None):
        captured["payload"] = payload
        captured["mode"] = mode_desc
        return "video_123"

    monkeypatch.setattr(api, "_submit_with_retry", fake_submit)

    await api._submit_video_v25(
        "a cat",
        reference_image_paths=[],
        first_frame="first.png",
        last_frame="last.png",
        duration=5,
    )

    payload = captured["payload"]
    assert payload["mode"] == "text"
    assert "first_frame" not in payload
    assert "last_frame" not in payload
    assert payload["size"] == "1080P"


async def test_poll_includes_model_name(api, monkeypatch):
    urls = []

    def fake_get(url, headers=None, timeout=None):
        urls.append(url)
        return FakeResponse(200, {"id": VID, "status": "completed", "progress": 100,
                                  "url": "https://cos.example/videos/task.mp4"})

    monkeypatch.setattr(av.requests, "get", fake_get)

    result = await api._poll_task(VID, key="k1")

    assert result["status"] == "completed"
    assert all(f"model_name={VIDEO_MODEL_30_PREVIEW}" in u for u in urls)


def test_simple_route_rejects_keyframes_for_text_only_model():
    from web.routes.task_creation_routes import _validate_simple_params

    with pytest.raises(HTTPException) as exc:
        _validate_simple_params(
            "keyframes", 5, "a cat", video_model=VIDEO_MODEL_30_PREVIEW,
        )
    assert exc.value.status_code == 422


def test_simple_route_accepts_text_for_text_only_model():
    from web.routes.task_creation_routes import _validate_simple_params

    _validate_simple_params(
        "t2v", 5, "a cat", video_model=VIDEO_MODEL_30_PREVIEW,
    )
