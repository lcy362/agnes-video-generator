"""付费档的快速重试抑制 + 模型槽位分流（v8.6）。

两条相互独立的约定，都在「付费 = 按次计费」这个前提下成立：

1. **快速重试只服务免费档**。它原本是为 Agnes 免费队列的 503 连打设计的；
   对按次计费的付费模型连打，一次生成会被打成许多次请求。
   - 钩子不做判定、不置 ``available``（进度页没有开关）；
   - ``POST /api/tasks/{id}/fast-retry`` 开启时直接 400。
2. **模型槽位分开存**。Infistar 的模型进 ``infistar.models``，Agnes 的仍在
   ``models.<kind>``——否则切回免费档时，付费档的模型 ID 会盖掉免费档的选择。
"""

import copy

import pytest

import core.config as config
from core.config import fast_retry_suppressed, set_selected_models
from core.pipelines import _PipelineFastRetryHook
from models.task import SimpleVideoTask

BUSY = {"status": 503, "code": "video_queue_full", "attempt": 0, "waited_s": 0.0}


class FakeTaskManager:
    def __init__(self):
        self.saved = 0

    def update_state(self, **kwargs):
        self.saved += 1


class FakePipeline:
    """钩子需要的最小流水线桩。"""

    def __init__(self, state):
        self.task_id = state.task_id
        self._state = state
        self.task_manager = FakeTaskManager()
        self.emits = []

    def _save_fast_retry(self):
        self.task_manager.update_state()

    def _emit_fast_retry(self, message_key, params):
        self.emits.append((message_key, dict(params)))


@pytest.fixture(autouse=True)
def _isolate_global_auto(monkeypatch):
    """隔离开发机 config.json 里的「自动快速重试」设置。"""
    import core.pipelines as pipelines_mod

    monkeypatch.setattr(
        pipelines_mod,
        "get_fast_retry_config",
        lambda: {"auto": False, "per_minute": 30, "minutes": 3},
        raising=False,
    )


# ── 判定函数 ────────────────────────────────────────────────────────


def test_infistar_lane_is_suppressed():
    assert fast_retry_suppressed("infistar", "jimeng-video-3.0") is True
    assert fast_retry_suppressed("Infistar", "") is True


def test_paid_agnes_model_is_suppressed():
    assert fast_retry_suppressed("", "agnes-video-2.5") is True
    assert fast_retry_suppressed("agnes", "agnes-video-2.5") is True


def test_free_snapshot_is_not_suppressed():
    """有快照且为免费档：不看当前配置（任务跑到一半切档不应改变本次判定）。"""
    assert fast_retry_suppressed("agnes", "agnes-video-2.5-flash") is False
    assert fast_retry_suppressed("", "agnes-video-2.5-flash") is False


def test_without_snapshot_reads_current_config(monkeypatch):
    monkeypatch.setattr(config, "uses_infistar", lambda kind: kind == "video")
    assert fast_retry_suppressed() is True

    monkeypatch.setattr(config, "uses_infistar", lambda kind: False)
    monkeypatch.setattr(config, "lane_model", lambda kind, lane=None: "agnes-video-2.5")
    assert fast_retry_suppressed() is True

    monkeypatch.setattr(config, "lane_model", lambda kind, lane=None: "agnes-video-2.5-flash")
    assert fast_retry_suppressed() is False


# ── 钩子：付费任务永远不进入快速模式 ──────────────────────────────────


def test_hook_never_offers_fast_retry_for_paid_task():
    state = SimpleVideoTask(task_id="t_paid")
    state.lane = "infistar"
    state.lane_model = "jimeng-video-3.0"
    state.fast_retry.available = True
    state.fast_retry.enabled = True
    state.fast_retry.consecutive_busy = 2
    p = FakePipeline(state)
    hook = _PipelineFastRetryHook(p)

    assert hook.decide(2, BUSY) is None
    assert state.fast_retry.enabled is False
    assert state.fast_retry.available is False
    assert state.fast_retry.chain_pending is False
    assert p.task_manager.saved == 1, "状态变更必须落盘，否则进度页仍会显示开关"
    assert p.emits == []


def test_hook_still_enables_for_free_task():
    """零回归：免费任务的状态机不变（连续 2 次忙信号后开放）。"""
    state = SimpleVideoTask(task_id="t_free")
    state.lane = "agnes"
    state.lane_model = "agnes-video-2.5-flash"
    p = FakePipeline(state)
    hook = _PipelineFastRetryHook(p)

    assert hook.decide(0, BUSY) is None
    assert hook.decide(1, BUSY) is None
    assert state.fast_retry.available is True
    assert p.emits and p.emits[0][0] == "progress.video.fast_retry.available"


# ── 模型槽位：付费档写 infistar.models ────────────────────────────────


def _patch_storage(monkeypatch, initial: dict):
    """把 config 读写换成内存字典，避免碰真实 config.json。"""
    store = {"cfg": copy.deepcopy(initial)}
    monkeypatch.setattr(config, "load_config", lambda: copy.deepcopy(store["cfg"]))
    monkeypatch.setattr(config, "save_config", lambda d: store.__setitem__("cfg", copy.deepcopy(d)))
    monkeypatch.setattr(config, "get_selected_models", lambda: {"text": "t", "image": "i", "video": "v"})
    return store


def test_paid_video_model_goes_to_the_infistar_slot(monkeypatch):
    monkeypatch.setattr(config, "uses_infistar", lambda kind: kind == "video")
    store = _patch_storage(
        monkeypatch,
        {"models": {"video": "agnes-video-2.5-flash"}, "infistar": {"models": {"video": "jimeng-video-3.0"}}},
    )

    set_selected_models(video="happywan")

    saved = store["cfg"]
    assert saved["infistar"]["models"]["video"] == "happywan"
    # Agnes 槽不能被付费档的模型覆盖：切回免费档还要用它
    assert saved["models"]["video"] == "agnes-video-2.5-flash"


def test_free_video_model_keeps_using_the_agnes_slot(monkeypatch):
    monkeypatch.setattr(config, "uses_infistar", lambda kind: False)
    store = _patch_storage(
        monkeypatch,
        {"models": {"video": "agnes-video-2.5-flash"}, "infistar": {"models": {"video": "happywan"}}},
    )

    set_selected_models(video="agnes-video-2.5")

    saved = store["cfg"]
    assert saved["models"]["video"] == "agnes-video-2.5"
    assert saved["infistar"]["models"]["video"] == "happywan"


def test_paid_empty_value_does_not_wipe_the_slot(monkeypatch):
    monkeypatch.setattr(config, "uses_infistar", lambda kind: kind == "video")
    store = _patch_storage(
        monkeypatch,
        {"models": {}, "infistar": {"models": {"video": "jimeng-video-3.0"}}},
    )

    set_selected_models(video="   ")

    assert store["cfg"]["infistar"]["models"]["video"] == "jimeng-video-3.0"
