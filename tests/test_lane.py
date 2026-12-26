"""v8.4 通道（Lane）单元测试：Agnes 免费档 / Infistar 付费档。

覆盖：
- 配置层：默认档位、未配置 Key 不允许切付费档、保存/掩码、按档取模型与 base_url
- Key 层：付费档用该通道自己的 Key，不读取 Agnes Key 池
- 视频层：付费档按 Infistar 文档口径组包（duration/resolution/ratio/content[]），
  且 Agnes 档组包行为完全不变
- 任务快照：建任务时写入档位与模型，历史任务（空串）不臆造

不发起任何真实网络请求：HTTP 全部 monkeypatch。
"""

import asyncio
import os
import tempfile

import pytest

import core.config as cfg


@pytest.fixture()
def isolated_config(monkeypatch):
    """把 config.json 指到临时目录，避免污染真实用户配置。"""
    tmp = tempfile.mkdtemp()
    monkeypatch.setattr(cfg, "CONFIG_DIR", tmp)
    monkeypatch.setattr(cfg, "CONFIG_FILE", os.path.join(tmp, "config.json"))
    monkeypatch.delenv("AGNES_API_KEY", raising=False)
    # key_manager 在模块导入时绑定了 get_api_keys，需单独打桩
    from core.api import key_manager as km

    monkeypatch.setattr(km, "get_api_keys", cfg.get_api_keys)
    monkeypatch.setattr(km, "_instance", None)
    monkeypatch.setattr(km, "_infistar_instance", None)
    monkeypatch.setattr(km, "_infistar_key", "")
    yield tmp
    km.reset_key_ring()


# ── 配置层 ────────────────────────────────────────────────────────────

def test_default_lane_is_agnes(isolated_config):
    assert cfg.get_active_lane() == cfg.LANE_AGNES
    assert cfg.is_infistar_lane() is False
    assert cfg.infistar_is_configured() is False


def test_cannot_select_paid_provider_without_key(isolated_config):
    """未配 Key 时不允许把任何一类切到 Infistar（避免切过去每个请求都 401）。"""
    with pytest.raises(ValueError):
        cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)
    assert cfg.get_kind_provider("video") == cfg.PROVIDER_AGNES


def test_unknown_lane_rejected(isolated_config):
    with pytest.raises(ValueError):
        cfg.set_active_lane("openai")


def test_save_infistar_masks_and_normalizes(isolated_config):
    lane = cfg.save_infistar_settings(
        base_url="https://infistar.cc/v1/", api_key="  sk-test-1234567890  ",
    )
    assert lane.enabled is True
    assert lane.base_url == "https://infistar.cc/v1"      # 去掉尾部斜杠
    assert lane.api_key == "sk-test-1234567890"           # 去空白
    assert cfg.mask_secret(lane.api_key) == "sk-***7890"  # 回传前端只给掩码


def test_infistar_base_url_must_be_http(isolated_config):
    with pytest.raises(ValueError):
        cfg.save_infistar_settings(base_url="ftp://example.com")


def test_lane_model_switches_with_lane(isolated_config):
    assert cfg.lane_model("video") == cfg.DEFAULT_VIDEO_MODEL
    cfg.save_infistar_settings(api_key="sk-test", models={"video": "jimeng-video-3.0"})
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("image", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)
    assert cfg.lane_model("video") == "jimeng-video-3.0"
    # Agnes 档的模型不受付费档配置影响
    assert cfg.lane_model("video", cfg.LANE_AGNES) == cfg.DEFAULT_VIDEO_MODEL


def test_infistar_defaults_when_models_unset(isolated_config):
    cfg.save_infistar_settings(api_key="sk-test")
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("image", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)
    for kind in ("text", "image", "video"):
        assert cfg.lane_model(kind) == cfg.INFISTAR_DEFAULT_MODELS[kind]


def test_api_key_and_base_url_follow_lane(isolated_config, monkeypatch):
    monkeypatch.setattr(cfg, "get_api_keys", lambda: ["agnes-key"])
    assert cfg.get_api_key() == "agnes-key"
    assert cfg.get_base_url_for_key("agnes-key").startswith("https://apihub.agnes-ai")

    cfg.save_infistar_settings(api_key="sk-infistar")
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("image", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)
    # 付费档只用自己那把 Key，绝不回落到 Agnes Key 池
    assert cfg.get_api_key() == "sk-infistar"
    assert cfg.get_base_url_for_key("sk-infistar") == cfg.DEFAULT_INFISTAR_BASE_URL

    cfg.reset_all_to_agnes()
    assert cfg.get_api_key() == "agnes-key"


def test_paid_kind_without_key_returns_empty(isolated_config, monkeypatch):
    """脏数据：标记走 Infistar 但没 Key → 该类型取到空串（让「未配置 Key」提示生效）。"""
    monkeypatch.setattr(cfg, "get_api_keys", lambda: ["agnes-key"])
    cfg.save_infistar_settings(api_key="")
    raw = cfg.load_config()
    raw.setdefault("models", {})["video_builtin"] = cfg.PROVIDER_INFISTAR
    cfg.save_config(raw)
    assert cfg.get_api_key_for("video") == ""
    assert cfg.get_api_key_for("text") == "agnes-key"


# ── Key 层 ────────────────────────────────────────────────────────────

def test_lane_key_ring_isolated(isolated_config, monkeypatch):
    from core.api import key_manager as km

    monkeypatch.setattr(km, "get_api_keys", lambda: ["k1", "k2"])
    km.reset_key_ring()

    ring = km.get_lane_key_ring()
    assert ring.keys == ["k1", "k2"]

    cfg.save_infistar_settings(api_key="sk-infistar")
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("image", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)
    ring2 = km.get_lane_key_ring()
    assert ring2.keys == ["sk-infistar"]
    assert ring2.has_multiple() is False
    km.reset_key_ring()


# ── 视频层 ────────────────────────────────────────────────────────────

class _FakeResp:
    def __init__(self, body, status=200):
        self._body = body
        self.status_code = status
        self.text = str(body)

    def json(self):
        return self._body

    def raise_for_status(self):
        assert self.status_code == 200


def _run(coro):
    """每次新建事件循环——同批其它测试可能已关闭默认 loop。"""
    return asyncio.run(coro)


async def _noop(*_a, **_k):
    return None


def _submit_payload(monkeypatch, av, model=None, **kwargs):
    """跑一次 submit_video，返回实际发出的 (url, payload)。

    构造客户端时显式传入当前档位的视频模型——真实运行时由
    ``deps.create_pipeline_for_type`` 注入 ``get_selected_models()["video"]``。
    """
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["payload"] = json
        return _FakeResp({"id": "task_abc"})

    monkeypatch.setattr(av.requests, "post", fake_post)
    monkeypatch.setattr(av, "get_video_submit_limiter", lambda: type(
        "L", (), {"acquire_async": staticmethod(_noop)})())
    api = av.AgnesVideoAPI(
        api_key="k", model=model or cfg.lane_model("video"),
        max_retries=1, retry_base_delay=0.001,
    )
    _run(api.submit_video(**kwargs))
    return captured


def test_infistar_video_payload(isolated_config, monkeypatch):
    import core.api.agnes_video as av

    cfg.save_infistar_settings(api_key="sk-test", models={"video": "jimeng-video-3.0"})
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("image", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)
    api_model = cfg.lane_model("video")

    captured = _submit_payload(
        monkeypatch, av, prompt="窗台上的猫", duration=6, width=720, height=1280,
    )
    payload = captured["payload"]
    assert captured["url"].endswith("/videos")
    assert payload["model"] == api_model == "jimeng-video-3.0"
    # Infistar 文档口径：duration / resolution / ratio（不是 seconds / size / aspect_ratio）
    assert payload["duration"] == 6
    assert payload["resolution"] == "720p"
    assert payload["ratio"] == "9:16"
    assert "seconds" not in payload and "size" not in payload


def test_infistar_video_reference_uses_content_array(isolated_config, monkeypatch, tmp_path):
    import core.api.agnes_video as av

    cfg.save_infistar_settings(api_key="sk-test")
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("image", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)

    img = tmp_path / "ref.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)

    captured = _submit_payload(
        monkeypatch, av, prompt="参考图里的人物",
        reference_image_paths=[str(img)], duration=5, width=1280, height=720,
    )
    payload = captured["payload"]
    assert payload["ratio"] == "16:9"
    content = payload["content"]
    assert content[0]["type"] == "image_url"
    assert content[0]["role"] == "reference_image"
    # 本地图走 Data URI，不再经 /images/generations 托管（付费档按张计费，省掉这次开销）
    assert content[0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert content[-1]["type"] == "text"


def test_infistar_video_keyframe_mode(isolated_config, monkeypatch):
    import core.api.agnes_video as av

    cfg.save_infistar_settings(api_key="sk-test")
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("image", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)

    captured = _submit_payload(
        monkeypatch, av, prompt="首尾帧过渡", duration=5, width=1280, height=720,
        first_frame="https://example.com/a.png",
        last_frame="https://example.com/b.png",
    )
    payload = captured["payload"]
    assert payload["image"] == "https://example.com/a.png"
    assert payload["last_frame"] == "https://example.com/b.png"
    assert "content" not in payload


def test_agnes_payload_unchanged(isolated_config, monkeypatch):
    """回归：免费档组包必须与接入付费档之前完全一致。"""
    import core.api.agnes_video as av

    monkeypatch.setattr(cfg, "get_api_keys", lambda: ["k1"])
    from core.api import key_manager as km
    monkeypatch.setattr(km, "get_api_keys", lambda: ["k1"])
    km.reset_key_ring()

    captured = _submit_payload(
        monkeypatch, av, prompt="窗台上的猫", duration=6, width=720, height=1280,
    )
    payload = captured["payload"]
    assert payload["mode"] == "text"
    assert payload["seconds"] == "6"
    assert payload["aspect_ratio"] == "9:16"
    assert "size" in payload
    assert "duration" not in payload and "ratio" not in payload


# ── 任务快照 ──────────────────────────────────────────────────────────

def test_task_lane_snapshot(isolated_config, monkeypatch):
    from core.task_manager import TaskManager
    from models.task import SimpleVideoTask, TaskType

    cfg.save_infistar_settings(api_key="sk-test", models={"video": "jimeng-video-3.0"})
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("image", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)

    state = SimpleVideoTask(task_id="abc", task_type=TaskType.SIMPLE, prompt="x")
    tm = TaskManager("abc", dir_name=tempfile.mkdtemp())
    monkeypatch.setattr(tm, "_save", lambda: None)
    tm.create(state)
    assert state.lane == cfg.LANE_INFISTAR
    assert state.lane_model == "jimeng-video-3.0"
    # v8.6：三类模型快照（诊断报告标注「这一单用了哪些模型」）
    assert state.models == cfg.get_selected_models()
    assert state.models["video"] == "jimeng-video-3.0"


def test_task_lane_snapshot_keeps_existing(isolated_config, monkeypatch):
    """已带档位的任务（如续传读回的旧状态）不被当前档位覆盖。"""
    from core.task_manager import TaskManager
    from models.task import SimpleVideoTask, TaskType

    cfg.save_infistar_settings(api_key="sk-test")
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("image", cfg.PROVIDER_INFISTAR)
    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)

    state = SimpleVideoTask(
        task_id="abc", task_type=TaskType.SIMPLE, prompt="x", lane="agnes",
    )
    tm = TaskManager("abc", dir_name=tempfile.mkdtemp())
    monkeypatch.setattr(tm, "_save", lambda: None)
    tm.create(state)
    assert state.lane == "agnes"


# ── v8.5：三类独立选供应商 ──────────────────────────────────────────

def test_kind_provider_defaults_to_agnes(isolated_config):
    for kind in cfg.MODEL_KINDS:
        assert cfg.get_kind_provider(kind) == cfg.PROVIDER_AGNES
    assert cfg.any_infistar_selected() is False


def test_only_one_kind_can_go_paid(isolated_config):
    """核心诉求：只有视频走付费时，文本与图像仍是免费档。"""
    cfg.save_infistar_settings(api_key="sk-test", models={"video": "jimeng-video-3.0"})
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)

    assert cfg.get_kind_provider("video") == cfg.PROVIDER_INFISTAR
    assert cfg.get_kind_provider("text") == cfg.PROVIDER_AGNES
    assert cfg.get_kind_provider("image") == cfg.PROVIDER_AGNES
    assert cfg.any_infistar_selected() is True

    models = cfg.get_selected_models()
    assert models["video"] == "jimeng-video-3.0"
    assert models["text"] == cfg.DEFAULT_TEXT_MODEL
    assert models["image"] == cfg.DEFAULT_IMAGE_MODEL


def test_set_kind_provider_requires_key(isolated_config):
    with pytest.raises(ValueError):
        cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)


def test_reset_all_to_agnes(isolated_config):
    """一键切回免费：三类供应商与模型 ID 全部复位。"""
    cfg.save_infistar_settings(api_key="sk-test")
    for kind in cfg.MODEL_KINDS:
        cfg.set_kind_provider(kind, cfg.PROVIDER_INFISTAR)
    assert cfg.any_infistar_selected() is True

    models = cfg.reset_all_to_agnes()
    assert cfg.any_infistar_selected() is False
    for kind in cfg.MODEL_KINDS:
        assert cfg.get_kind_provider(kind) == cfg.PROVIDER_AGNES
        assert models[kind] == cfg.DEFAULT_MODELS[kind]


def test_legacy_active_lane_migrates(isolated_config):
    """v8.4 的全局 active_lane 一次性展开成三类记录，且幂等。"""
    cfg.save_infistar_settings(api_key="sk-test")
    raw = cfg.load_config()
    raw["active_lane"] = cfg.PROVIDER_INFISTAR
    cfg.save_config(raw)

    assert cfg.migrate_legacy_lane() is True
    assert cfg.migrate_legacy_lane() is False          # 幂等
    for kind in cfg.MODEL_KINDS:
        assert cfg.get_kind_provider(kind) == cfg.PROVIDER_INFISTAR
    assert "active_lane" not in cfg.load_config()


def test_per_kind_key_and_base(isolated_config, monkeypatch):
    """付费类拿 infistar 的 Key/base，免费类拿 agnes 的。"""
    monkeypatch.setattr(cfg, "get_api_keys", lambda: ["agnes-key"])
    cfg.save_infistar_settings(api_key="sk-infistar")
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)

    assert cfg.get_api_key_for("video") == "sk-infistar"
    assert cfg.get_api_key_for("text") == "agnes-key"
    assert cfg.get_base_url_for_kind("video") == cfg.DEFAULT_INFISTAR_BASE_URL
    assert cfg.get_base_url_for_kind("text", "agnes-key").startswith("https://apihub.agnes-ai")


def test_kind_key_ring_isolated(isolated_config, monkeypatch):
    from core.api import key_manager as km

    monkeypatch.setattr(km, "get_api_keys", lambda: ["k1", "k2"])
    km.reset_key_ring()
    cfg.save_infistar_settings(api_key="sk-infistar")
    cfg.set_kind_provider("image", cfg.PROVIDER_INFISTAR)

    assert km.get_kind_key_ring("text").keys == ["k1", "k2"]
    assert km.get_kind_key_ring("image").keys == ["sk-infistar"]
    km.reset_key_ring()


@pytest.fixture
def overlapping_keys(isolated_config, monkeypatch):
    """#269：两个配置栏误填同一个值，Agnes Key 明确绑定国内站。"""
    monkeypatch.setattr(cfg, "_collect_env_keys", lambda: [])
    cfg.set_api_keys(["shared-test-key"])
    cfg.set_api_key_domains({"shared-test-key": "cn"})
    cfg.save_infistar_settings(api_key="shared-test-key")
    cfg.reset_all_to_agnes()
    return "https://api.agnes-ai.cn/v1"


def test_chat_routes_by_provider_not_key_value(overlapping_keys):
    from core.api.rate_limiter import request_with_key_rotation

    seen = []

    def post(url, **kwargs):
        seen.append(url)
        return _FakeResp({})

    for provider in (cfg.PROVIDER_AGNES, cfg.PROVIDER_INFISTAR, cfg.PROVIDER_AGNES):
        cfg.set_kind_provider("text", provider)
        request_with_key_rotation(post, "/chat/completions", kind="text")
    assert seen == [f"{base}/chat/completions" for base in (
        overlapping_keys, cfg.DEFAULT_INFISTAR_BASE_URL, overlapping_keys,
    )]


def test_inflight_chat_keeps_its_gateway(overlapping_keys):
    """修改网关只影响下一次请求，不改变正在重试的请求。"""
    from core.api.rate_limiter import request_with_key_rotation

    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)
    seen = []

    def post(url, **kwargs):
        seen.append(url)
        if len(seen) == 1:
            cfg.save_infistar_settings(base_url="https://infistar.cc/v1")
            return _FakeResp({}, status=503)
        return _FakeResp({})

    request_with_key_rotation(post, "/chat/completions")
    request_with_key_rotation(post, "/chat/completions")
    assert seen == [f"{cfg.DEFAULT_INFISTAR_BASE_URL}/chat/completions"] * 2 + [
        "https://infistar.cc/v1/chat/completions",
    ]


def test_agnes_media_ignores_matching_infistar_key(overlapping_keys, monkeypatch):
    from core.api import agnes_image as ai, agnes_video as av

    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)
    urls = []

    def post(url, **kwargs):
        urls.append(url)
        return _FakeResp({"id": "job", "data": [{"url": "https://example.com/ref.png"}]})

    monkeypatch.setattr(ai.requests, "post", post)
    limiter = type("Limiter", (), {"acquire_async": staticmethod(_noop)})()
    monkeypatch.setattr(ai, "get_rate_limiter", lambda: limiter)
    monkeypatch.setattr(av, "get_video_submit_limiter", lambda: limiter)
    _run(ai.AgnesImageAPI("unused").generate_single_image("test"))
    video = av.AgnesVideoAPI("unused")
    _run(video.submit_video(prompt="test", duration=5))
    assert urls == [f"{overlapping_keys}/images/generations", f"{overlapping_keys}/videos"]
    assert video._task_bases["job"]["base_url"] == overlapping_keys


def test_mixed_catalog_uses_only_agnes_keys(overlapping_keys, monkeypatch):
    from core.api import agnes_models

    cfg.save_infistar_settings(api_key="paid-test-key")
    cfg.set_kind_provider("text", cfg.PROVIDER_INFISTAR)
    seen = []

    def get(url, headers, **kwargs):
        seen.append((url, headers["Authorization"]))
        return _FakeResp({"data": []})

    monkeypatch.setattr(agnes_models.requests, "get", get)
    agnes_models.fetch_available_models(cfg.get_api_key())
    # 无 Agnes Key 时应使用内置兜底，不能借用调用方传入的 Infistar Key。
    cfg.set_api_keys([])
    agnes_models.fetch_available_models(cfg.get_api_key())
    assert seen == [(f"{overlapping_keys}/models?all=true", "Bearer shared-test-key")]


# ── v8.5：视频提交与轮询必须用同一个 base_url ──────────────────────

def test_poll_reuses_submit_base_url(isolated_config, monkeypatch):
    """核心回归：任务运行中改 Key / 切供应商，轮询仍打提交时的 base_url。

    历史 bug：轮询按「Key → 当前供应商」反查 base_url，用户改了 Infistar 的 Key
    或切了供应商后，旧任务会退回 Agnes 域名去轮询 Infistar 的任务，必然 404。
    """
    import core.api.agnes_video as av

    cfg.save_infistar_settings(api_key="sk-infistar-OLD")
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)

    api = av.AgnesVideoAPI(api_key="sk-infistar-OLD", model="jimeng-video-3.0")
    api._remember_task_key(
        "task_x", "sk-infistar-OLD",
        base_url="https://infistar.cc/v1", poll_style=av.POLL_STYLE_REST,
    )

    # 用户在任务运行中换了 Key，并切回免费档
    cfg.save_infistar_settings(api_key="sk-infistar-NEW")
    cfg.reset_all_to_agnes()

    bound = api._task_bases["task_x"]
    assert bound["base_url"] == "https://infistar.cc/v1"
    url = av._poll_url_for_style(
        "sk-infistar-OLD", "task_x", "", av.POLL_STYLE_REST,
        base_url=bound["base_url"],
    )
    assert url == "https://infistar.cc/v1/videos/task_x"
    # 对照：不传 base_url 的旧行为会退到 Agnes 域名（证明绑定确实起作用）
    assert av._poll_url_for_style(
        "sk-infistar-OLD", "task_x", "", av.POLL_STYLE_REST,
    ).startswith("https://apihub.agnes-ai")


def test_poll_style_bound_to_task(isolated_config):
    """端点风格也固化：Infistar 任务即使后来切回免费档，仍只查 REST。"""
    import core.api.agnes_video as av

    cfg.save_infistar_settings(api_key="sk-x-1234567890")
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)
    api = av.AgnesVideoAPI(api_key="sk-x-1234567890", model="jimeng-video-3.0")
    api._remember_task_key(
        "t1", "sk-x-1234567890",
        base_url="https://infistar.cc/v1", poll_style=av.POLL_STYLE_REST,
    )
    cfg.reset_all_to_agnes()
    assert api._task_bases["t1"]["poll_style"] == av.POLL_STYLE_REST


def test_legacy_task_without_binding_falls_back(isolated_config):
    """旧任务（无绑定记录）仍能工作：回退到按 Key 反查的旧逻辑。"""
    import core.api.agnes_video as av

    assert av._poll_url_for_style("k", "t", "", av.POLL_STYLE_REST, base_url="").endswith(
        "/videos/t"
    )


# ── v8.6：Agnes 自有付费模型必须留在 agnes 分组 ──────────────────────

def test_agnes_paid_model_stays_in_agnes_group(isolated_config):
    """agnes-video-2.5 是 Agnes 自家的付费模型，不能因为付费就被归到 Infistar。

    它应出现在 agnes 分组的模型目录里（前端再标注「付费」），
    而不是只在切到 Infistar 供应商时才可见。
    """
    from core.config import get_video_model_capabilities

    caps = get_video_model_capabilities()
    assert caps["agnes-video-2.5"]["price"] == "paid"
    assert caps["agnes-video-2.5-flash"]["price"] == "free"

    # 接口正常时，agnes 分组的视频目录应同时含免费款与付费款
    # （接口失败时走兜底列表，兜底只放免费模型——避免推荐可能 4xx 的付费模型）
    import core.api.agnes_models as models_mod

    fake = {
        "data": [
            {"id": "agnes-video-2.5-flash"},
            {"id": "agnes-video-2.5"},
            {"id": "agnes-3.0-flash"},
        ]
    }

    class _Resp:
        status_code = 200

        @staticmethod
        def json():
            return fake

    orig_get = models_mod.requests.get
    models_mod.requests.get = lambda *a, **k: _Resp()
    try:
        video = models_mod._fetch_agnes_models("dummy").get("video", [])
    finally:
        models_mod.requests.get = orig_get

    assert "agnes-video-2.5" in video
    assert "agnes-video-2.5-flash" in video


def test_agnes_paid_model_not_listed_under_infistar(isolated_config):
    """切到 Infistar 后，Agnes 的付费模型不出现在 Infistar 目录里（两者是不同供应商）。"""
    cfg.save_infistar_settings(api_key="sk-test")
    cfg.set_kind_provider("video", cfg.PROVIDER_INFISTAR)

    from core.config import INFISTAR_MODEL_PRESETS

    assert "agnes-video-2.5" not in INFISTAR_MODEL_PRESETS["video"]
