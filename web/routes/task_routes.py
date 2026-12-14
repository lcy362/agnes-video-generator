"""任务路由：列表 / 详情 / 恢复 / 停止 / 并发状态。"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import List

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile

from core.config import (
    api_key_missing_msg,
    get_api_key,
    get_max_ref_images,
    get_selected_models,
)
from core.i18n_backend import translate
from core.pipelines import ALL_CHECKPOINTS, compute_current_checkpoint
from core.task_manager import TaskManager
from models.task import (
    AnchorVideoTask,
    CreativeVideoTask,
    ManuscriptVideoTask,
    PoetryVideoTask,
    SimpleImageTask,
    SimpleVideoTask,
    StepStatus,
    TaskType,
)
from web import app_state, deps, helpers
from web.log_safe import safe_log

logger = logging.getLogger(__name__)

router = APIRouter(tags=["tasks"])


@router.get("/api/tasks")
async def list_tasks(limit: int = 0, offset: int = 0, status: str = ""):
    """任务列表（优化路线图 1.4：状态过滤 + 分页）。

    Args:
        limit: 每页条数；0 表示不分页（返回全部）
        offset: 跳过前 N 条
        status: 逗号分隔的状态过滤（如 ``running,queued,pending``）；空为不过滤
    """
    tm = TaskManager("_")
    tasks = tm.list_tasks()
    # 1.4：状态过滤 + 分页在轻量字段阶段完成，避免为被过滤/截断的任务
    # 做完整状态加载（此前列表对每个任务都做一次 Pydantic 完整校验）
    if status:
        statuses = {s.strip() for s in status.split(",") if s.strip()}
        tasks = [t for t in tasks if t.get("status") in statuses]
    total = len(tasks)
    if offset:
        tasks = tasks[offset:]
    if limit > 0:
        tasks = tasks[:limit]

    for t in tasks:
        task_tm = TaskManager(t["task_id"], dir_name=t.get("dir_name"))
        state = task_tm.load()
        if state:
            t["final_video_file"] = state.final_video_file
            t["task_type"] = state.task_type
            # 创意视频特有字段
            if isinstance(state, CreativeVideoTask):
                t["scene_count"] = state.scene_count
                t["idea"] = state.idea[:100] if state.idea else ""
            # 稿件视频特有字段
            elif isinstance(state, ManuscriptVideoTask):
                t["paragraph_count"] = len(state.paragraphs)
                t["manuscript_text"] = state.manuscript_text[:100] if state.manuscript_text else ""
            # 数字人口播
            elif isinstance(state, AnchorVideoTask):
                t["script_text"] = state.script_text[:100] if state.script_text else ""
                t["anchor_prompt"] = state.anchor_prompt[:100] if state.anchor_prompt else ""
                t["paragraph_count"] = len(state.paragraphs)
            # 简单视频
            elif isinstance(state, SimpleVideoTask):
                t["prompt"] = state.prompt[:100] if state.prompt else ""
                t["mode"] = state.mode
            # 诗歌视频
            elif isinstance(state, PoetryVideoTask):
                t["poem_text"] = state.poem_text[:100] if state.poem_text else ""
            # 简单图片
            elif isinstance(state, SimpleImageTask):
                t["prompt"] = state.prompt[:100] if state.prompt else ""
                t["size"] = state.size

            # v6.0 手动模式：列表徽标判断（PENDING + current_checkpoint 非空 = 等待你操作）
            mc = getattr(state, "manual_config", None)
            t["current_mode"] = "manual" if (mc and mc.enabled) else "auto"
            t["current_checkpoint"] = (mc.current_checkpoint if mc else "") or ""
            t["awaiting_user"] = bool(
                t["current_mode"] == "manual"
                and state.status == StepStatus.PENDING
                and t["current_checkpoint"]
            )
    # 1.4：total 为过滤后的总数（分页前），供前端做分页控件
    return {"tasks": tasks, "total": total}


@router.get("/api/tasks/{task_id}")
async def get_task(task_id: str, response: Response):
    dir_name = helpers.find_dir_name(task_id)
    tm = TaskManager(task_id, dir_name=dir_name)
    state = tm.load()
    if not state:
        raise HTTPException(status_code=404, detail="Task not found")
    # v8.0：这是个 1s 级轮询端点（快速模式期间），必须显式禁止任何缓存。
    # 浏览器对无 Cache-Control 的 GET 会做启发式缓存，导致「已发 N 次」
    # 与进度看起来完全不刷新。
    response.headers["Cache-Control"] = "no-store, max-age=0"
    data = state.model_dump()
    data["dir_name"] = dir_name
    # 后台是否有活跃 pipeline（v6.1）：前端据此区分「运行中/排队中」与
    # 「服务重启后遗留的 pending/queued（需点击续传）」，避免误导用户。
    data["active"] = task_id in app_state.active_pipelines
    # GA 埋点：合并 error_collector 内存聚合的上游报错（按状态码计数，
    # 前端轮询到新增量即上报 api_error 事件）。读合并而非写盘，避免与
    # 流水线自己的 TaskManager 落盘互相覆盖。
    from core.api.error_collector import get_task_upstream_errors

    data["upstream_errors"] = get_task_upstream_errors(task_id)
    return data


# ── v6.1 二期：任务诊断端点 ──
_ERROR_LOG_MAX_MESSAGE = 800  # 错误消息截断长度（诊断报告用，不含 prompt 全文与 response_body）
# v6.2.2：完整 traceback 截断长度（相对长，供定位环境级异常如 [WinError 2]）
_ERROR_TRACEBACK_MAX = 6000

# 需要从 error log 暴露给前端的字段（敏感字段：prompt / system_prompt / response_body / extra 一律不返回）
_DIAG_LOG_FIELDS = (
    "timestamp",
    "task_id",
    "model_type",
    "api_method",
    "error_type",
    "status_code",
    "error_message",
    "retry_count",
)


def _find_error_log_dir() -> Path:
    """定位 error_logs 目录（与 error_collector 一致：激活工作空间根 / server 目录）。"""
    from core.api.error_collector import _get_log_dir

    return _get_log_dir()


def _iter_error_logs() -> list[dict]:
    """读取 error_logs/ 下全部 JSON 日志，非法/损坏条目跳过。"""
    log_dir = _find_error_log_dir()
    if not log_dir.exists():
        return []
    logs = []
    for p in sorted(log_dir.glob("*.json")):
        try:
            with open(p, "r", encoding="utf-8") as f:
                logs.append(json.load(f))
        except Exception:
            continue
    return logs


def _sanitize_log(log: dict) -> dict:
    """仅暴露诊断所需字段，杜绝 prompt / response_body / extra 泄漏。"""
    out = {}
    for k in _DIAG_LOG_FIELDS:
        v = log.get(k, "")
        if k == "error_message":
            v = (v or "")[: _ERROR_LOG_MAX_MESSAGE]
        out[k] = v
    return out


@router.get("/api/tasks/{task_id}/diagnostics")
async def get_task_diagnostics(task_id: str):
    """返回任务摘要 + 该任务关联的模型调用错误详情（v6.1 二期，PRD FR9）。

    任务摘要：status / current_step / current_message / 时间戳。
    错误列表：优先 ``task_id`` 精确匹配；不足时按任务时间窗口（created_at ~ updated_at
    + 2h 余量）兜底，避免串入无关任务的旧日志。字段不含 prompt 全文与 response_body，
    error_message 截断。

    前端在 FeedbackPanel 展开时拉取；端点失败 / 404 时前端静默降级为纯前端版报告。
    """
    dir_name = helpers.find_dir_name(task_id)
    tm = TaskManager(task_id, dir_name=dir_name)
    state = tm.load()
    if not state:
        raise HTTPException(status_code=404, detail="Task not found")

    summary = {
        "task_id": task_id,
        "task_type": state.task_type,
        "status": state.status,
        "current_step": state.current_step,
        "current_message": (state.current_message or "")[:_ERROR_LOG_MAX_MESSAGE],
        "error_traceback": (state.error_traceback or "")[:_ERROR_TRACEBACK_MAX],
        "created_at": state.created_at or "",
        "updated_at": state.updated_at or "",
    }

    # 精确匹配优先：error log 中 task_id == 本任务
    logs = _iter_error_logs()
    exact = [log for log in logs if log.get("task_id") == task_id]

    # 时间窗口兜底：created_at ~ updated_at（+ 2h 余量），且未在精确集合中
    windowed = []
    if len(exact) < 1:
        start = _parse_ts(state.created_at)
        end = _parse_ts(state.updated_at)
        if start or end:
            if end is None:
                end = start + timedelta(hours=2)
            else:
                end = end + timedelta(hours=2)
            windowed = [
                log for log in logs
                if log.get("task_id") != task_id and _in_window(log.get("timestamp"), start, end)
            ]

    matched = (exact + windowed)[:20]
    logger.info(f"[Diagnostics] Task {task_id}: {len(exact)} exact + {len(windowed)} windowed matches")
    return {
        "ok": True,
        "task_id": task_id,
        "summary": summary,
        "match_source": "exact" if exact else ("window" if windowed else "none"),
        "error_logs": [_sanitize_log(log) for log in matched],
    }


def _parse_ts(value: str) -> datetime | None:
    """解析 ISO 时间戳；失败返回 None。"""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def _in_window(ts_value: str, start: datetime | None, end: datetime | None) -> bool:
    """判断时间戳是否落在 [start, end] 窗口内。"""
    ts = _parse_ts(ts_value)
    if ts is None:
        return False
    if start and ts < start:
        return False
    if end and ts > end:
        return False
    return True


@router.post("/api/tasks/{task_id}/resume")
async def resume_task(task_id: str):
    api_key = get_api_key()
    if not api_key:
        # v7.0（issue #64）：按请求 UI 语言返回中/英文提示
        raise HTTPException(status_code=400, detail=api_key_missing_msg())

    # 关键段串行化：check 与 insert 之间存在多个 await 让出点，快速重复 resume
    # 会让两次请求都通过 "task not in active_pipelines" 检查并各自启动 pipeline，
    # 导致同任务双重运行、状态文件交叉写入。
    async with app_state.get_pipeline_lock(task_id):
        if task_id in app_state.active_pipelines:
            existing = app_state.active_pipelines[task_id]
            if existing._stop_event.is_set():
                logger.info("[Resume] Replacing stopped pipeline for task %s",
                            safe_log(task_id))
                del app_state.active_pipelines[task_id]
            else:
                raise HTTPException(status_code=400, detail="Task is already running")

        dir_name = helpers.find_dir_name(task_id)
        tm = TaskManager(task_id, dir_name=dir_name)
        state = tm.load()
        if not state:
            raise HTTPException(status_code=404, detail="Task not found")

        if state.status == StepStatus.COMPLETED:
            raise HTTPException(status_code=400, detail="Task is already completed")

        # v8.0：续传视为一次新的运行，重置快速重试的「本轮」状态。
        # 否则上次失败/停止前已 available=True（连续 2 次 503）的任务，一点续传
        # 就会立刻显示快速重试开关——那是上一轮留下的残留，不是本轮的真实状态。
        cfg = getattr(state, "fast_retry", None)
        if cfg is not None and (
            cfg.available or cfg.enabled or cfg.consecutive_busy or cfg.attempts
            or cfg.started_at or cfg.auto or cfg.auto_off
            # v8.4：接力等待状态也要参与判定，避免「上轮到期后停在等待接力」
            or cfg.chain_pending or cfg.rounds
        ):
            cfg.available = False
            cfg.enabled = False
            cfg.consecutive_busy = 0
            cfg.attempts = 0
            cfg.started_at = ""
            cfg.finished_reason = ""
            # v8.0：新一轮重置「自动」标记与「本任务内已手动关闭」抑制，
            # 否则上一轮关过自动模式的任务续传后也不会再自动开启。
            cfg.auto = False
            cfg.auto_off = False
            # v8.4：续传是新一次运行，接力轮次与到期等待一并清零
            cfg.chain_pending = False
            cfg.chain_started_at = ""
            cfg.rounds = 0
            try:
                tm.update_state()
            except Exception as e:
                logger.warning(
                    "[Resume] reset fast_retry failed for task %s: %s",
                    safe_log(task_id), e,
                )
            logger.info("[Resume] Task %s: fast_retry state reset for a new run", safe_log(task_id))

        # v8.3：长任务模式续传 = 新一轮预算（保留开关与超时配置，只清计时与收尾原因），
        # 否则上一次跑满一小时的等待会让续传任务一启动就到期。
        lt = getattr(state, "long_task", None)
        if lt is not None and (lt.waited_s or lt.started_at or lt.finished_reason or lt.last_reason):
            lt.waited_s = 0.0
            lt.started_at = ""
            lt.finished_reason = ""
            lt.last_reason = ""
            try:
                tm.update_state()
            except Exception as e:
                logger.warning(
                    "[Resume] reset long_task failed for task %s: %s",
                    safe_log(task_id), e,
                )
            logger.info("[Resume] Task %s: long_task budget reset for a new run", safe_log(task_id))

        logger.info("[Resume] Starting resume for task %s, type=%s, status=%s",
                    safe_log(task_id), state.task_type, state.status)

        # v2.0：根据 task_type 选择对应的 Pipeline
        pipeline = deps.create_pipeline_for_type(state.task_type, api_key, task_id, dir_name)
        app_state.active_pipelines[task_id] = pipeline

        app_state.launch_background_task(deps.run_pipeline_with_concurrency(pipeline, state, tm))
    return {"ok": True, "task_id": task_id, "dir_name": dir_name}


@router.post("/api/tasks/{task_id}/scene-refs")
async def set_scene_reference_images(
    task_id: str,
    scene_index: int = Form(...),
    reference_images: List[UploadFile] = File([]),
):
    """逐场景补图（v8.1）：仅在任务暂停等待补图时允许调用。

    拆段（scenes）之后、提交视频之前，用户可给某一段上传/替换多张内容图；
    覆盖语义（``scenes[i].ref_images`` 整体替换）。人物板 / 风格板占用的额度
    会先从模型上限里扣掉，剩余部分才是本段可传张数。

    Args:
        task_id: 任务 id。
        scene_index: 场景/段落序号（0 基）。
        reference_images: 该段内容图（可多张，顺序即 ``<Picture N>``）。

    Raises:
        HTTPException: 404 任务不存在 / 409 任务未处于暂停补图状态 /
            422 序号越界或张数超限。
    """
    # 延迟导入：避免与任务创建路由模块形成循环依赖
    from web.routes.task_creation_routes import _save_upload_file

    dir_name = helpers.find_dir_name(task_id)
    tm = TaskManager(task_id, dir_name=dir_name)
    state = tm.load()
    if not state:
        raise HTTPException(status_code=404, detail="Task not found")

    mc = getattr(state, "manual_config", None)
    paused = bool(
        mc and mc.enabled and state.status == StepStatus.PENDING and mc.current_checkpoint
    )
    if not paused:
        # 运行中改参数会让已完成/在途的段落与磁盘不一致，必须拒绝
        raise HTTPException(
            status_code=409,
            detail=translate("error.scene_refs_not_paused", getattr(state, "ui_language", "zh")),
        )

    scenes = list(getattr(state, "scenes", None) or [])
    if scene_index < 0 or scene_index >= len(scenes):
        raise HTTPException(
            status_code=422,
            detail=translate(
                "error.scene_index_invalid", getattr(state, "ui_language", "zh"),
                index=scene_index, total=len(scenes),
            ),
        )

    uploads = [
        f for f in (reference_images if isinstance(reference_images, (list, tuple)) else [])
        if f and getattr(f, "filename", "")
    ]
    video_model = get_selected_models()["video"]
    system_used = len(getattr(state, "character_plate", None) or []) + len(
        getattr(state, "style_plate", None) or [])
    if getattr(state, "link_shots", False):
        system_used += 1  # 路径 K 还要给衔接静帧留 1 张
    remaining = max(get_max_ref_images(video_model) - system_used, 1)
    if len(uploads) > remaining:
        raise HTTPException(
            status_code=422,
            detail=translate(
                "validation.too_many_ref_images", getattr(state, "ui_language", "zh"),
                max=remaining, current=len(uploads),
            ),
        )

    upload_dir = helpers.get_upload_dir()
    saved: List[str] = []
    for seq, upload in enumerate(uploads):
        saved.append(await _save_upload_file(
            upload, upload_dir, f"{task_id}_sref_{scene_index}_{seq}",
            scene_index=scene_index + 1,
        ))

    scenes[scene_index].ref_images = saved
    tm.update_state(scenes=[s.model_dump() for s in scenes])
    logger.info(
        "[SceneRefs] Task %s scene %d: %d image(s) saved (remaining quota %d)",
        safe_log(task_id), scene_index, len(saved), remaining,
    )
    return {
        "ok": True,
        "task_id": task_id,
        "scene_index": scene_index,
        "ref_images": saved,
        "remaining": remaining,
    }


@router.post("/api/tasks/{task_id}/stop")
async def stop_task(task_id: str):
    if task_id not in app_state.active_pipelines and task_id not in app_state._queued_tasks:
        raise HTTPException(status_code=400, detail="Task is not running")

    # 停止运行中的 pipeline
    if task_id in app_state.active_pipelines:
        pipeline = app_state.active_pipelines[task_id]
        pipeline.stop()

    dir_name = helpers.find_dir_name(task_id)
    tm = TaskManager(task_id, dir_name=dir_name)
    state = tm.load()
    if state and state.status in (StepStatus.RUNNING, StepStatus.QUEUED):
        tm.update_state(status=StepStatus.PENDING)
        logger.info("[Stop] Task %s status -> pending", safe_log(task_id))

    logger.info("[Stop] Task %s stop requested", safe_log(task_id))
    return {"ok": True, "task_id": task_id}


@router.post("/api/tasks/{task_id}/fast-retry")
async def set_fast_retry(
    task_id: str,
    enabled: bool = Form(...),
    per_minute: int = Form(0),
    minutes: int = Form(0),
    remember: bool = Form(False),
    interval_minutes: int = Form(0),
):
    """开关「快速重试模式」（v7.7 / v8.0 增加 remember）。

    背景：视频提交连续遇到 2 次队列繁忙（503 ``video_queue_full``）后，任务状态
    里 ``fast_retry.available`` 置 True，前端进度页据此显示开关。用户开启后，
    提交循环按 ``60/per_minute`` 秒连打（不占共享视频提交桶、不消耗常规忙轨
    次数），提交成功或到达 ``minutes`` 分钟后自动恢复正常节奏。

    v8.0：``remember=True``（用户勾了「以后自动」）时，同时把本次的 x / y 写进
    **全局设置**并打开 ``auto``——此后任何任务连续 2 次忙信号都会自动进入快速
    重试，不用再点开关。不带该参数时行为与 v7.7 完全一致（只影响本次任务）。

    v8.4：``interval_minutes``（两轮间隔 X）——一轮到期后回到常规节奏重试，
    累计满 X 分钟自动再开一轮（直到成功 / 用户关闭 / 长任务预算耗尽）。

    隔离性：本端点只改任务状态里的 ``fast_retry`` 字段（+ 可选的全局设置）；
    未开启时（或任务类型没有该字段时）行为与升级前完全一致，不影响
    ``retry_policy`` 的两轨判定。

    Args:
        task_id: 任务 id。
        enabled: True 开启 / False 关闭。
        per_minute: 每分钟重试次数 x（0 = 用 ``AGNES_FAST_RETRY_PER_MINUTE``）。
        minutes: 持续分钟数 y（0 = 用 ``AGNES_FAST_RETRY_MINUTES``）。
        remember: 仅 ``enabled=True`` 有意义：把本次参数记为「以后自动」。
        interval_minutes: 两轮快速重试之间的常规节奏间隔 X（0 = 保留当前值，
            1–60 分钟）。

    Returns:
        ``{"ok": True, "task_id": ..., "fast_retry": {...最新状态...},
            "fast_retry_settings": {...全局设置...}}``
    """
    from core.api.fast_retry import (
        FAST_RETRY_MAX_INTERVAL_MINUTES,
        FAST_RETRY_MAX_MINUTES,
        FAST_RETRY_MAX_PER_MINUTE,
        FAST_RETRY_MIN_INTERVAL_MINUTES,
        FAST_RETRY_MIN_MINUTES,
        FAST_RETRY_MIN_PER_MINUTE,
        clamp_interval_minutes,
    )
    from core.config import (
        fast_retry_suppressed,
        get_fast_retry_config,
        get_settings,
        set_fast_retry_config,
    )

    dir_name = helpers.find_dir_name(task_id)
    # 运行中优先复用流水线的 TaskManager：它的 _state 就是流水线正在写的那一份，
    # 用它落盘可避免「两份缓存互相覆盖」（端点另建实例读改写会把流水线进度冲掉）。
    pipeline = app_state.active_pipelines.get(task_id)
    tm = pipeline.task_manager if pipeline is not None else TaskManager(task_id, dir_name=dir_name)
    state = tm.get_state() or tm.load()
    if not state:
        raise HTTPException(status_code=404, detail="Task not found")

    cfg = getattr(state, "fast_retry", None)
    if cfg is None:
        raise HTTPException(status_code=400, detail="Fast retry is not supported for this task")

    settings = get_settings()
    if per_minute and not (FAST_RETRY_MIN_PER_MINUTE <= per_minute <= FAST_RETRY_MAX_PER_MINUTE):
        raise HTTPException(status_code=422, detail=translate(
            "fast_retry.invalid_range", None,
            xmin=FAST_RETRY_MIN_PER_MINUTE, xmax=FAST_RETRY_MAX_PER_MINUTE,
            ymin=FAST_RETRY_MIN_MINUTES, ymax=FAST_RETRY_MAX_MINUTES,
        ))
    if minutes and not (FAST_RETRY_MIN_MINUTES <= minutes <= FAST_RETRY_MAX_MINUTES):
        raise HTTPException(status_code=422, detail=translate(
            "fast_retry.invalid_range", None,
            xmin=FAST_RETRY_MIN_PER_MINUTE, xmax=FAST_RETRY_MAX_PER_MINUTE,
            ymin=FAST_RETRY_MIN_MINUTES, ymax=FAST_RETRY_MAX_MINUTES,
        ))

    if interval_minutes and not (
        FAST_RETRY_MIN_INTERVAL_MINUTES <= interval_minutes <= FAST_RETRY_MAX_INTERVAL_MINUTES
    ):
        raise HTTPException(status_code=422, detail=translate(
            "fast_retry.invalid_interval", None,
            imin=FAST_RETRY_MIN_INTERVAL_MINUTES,
            imax=FAST_RETRY_MAX_INTERVAL_MINUTES,
        ))

    x = int(per_minute or settings.agnes_fast_retry_per_minute)
    y = int(minutes or settings.agnes_fast_retry_minutes)
    x = max(FAST_RETRY_MIN_PER_MINUTE, min(FAST_RETRY_MAX_PER_MINUTE, x))
    y = max(FAST_RETRY_MIN_MINUTES, min(FAST_RETRY_MAX_MINUTES, y))

    if enabled and fast_retry_suppressed(
        getattr(state, "lane", "") or "",
        getattr(state, "lane_model", "") or "",
    ):
        raise HTTPException(
            status_code=400,
            detail=translate("fast_retry.paid_disabled", None),
        )

    if enabled:
        # 只有「连续 2 次忙信号」之后才允许开启（避免对健康任务做高频空转）
        if not (cfg.available or cfg.enabled):
            raise HTTPException(
                status_code=400,
                detail=translate("fast_retry.not_available", None),
            )
        cfg.enabled = True
        cfg.auto = False          # 用户手动开启 → 不标自动（与钩子的自动分支区分）
        cfg.auto_off = False      # 重新开启即恢复「自动模式」资格
        cfg.per_minute = x
        cfg.minutes = y
        if interval_minutes:
            cfg.interval_minutes = clamp_interval_minutes(interval_minutes)
        # 用户手动开启 = 新的一轮，清掉落期后的接力等待
        cfg.chain_pending = False
        cfg.chain_started_at = ""
        cfg.attempts = 0          # 每轮开启重新计数（面板展示「已发 N 次」）
        cfg.started_at = datetime.now().isoformat(timespec="seconds")
        cfg.finished_reason = ""
        # 界面与进度消息统一用「次/分钟」，与 per_minute 存储一致
        msg_key, msg_params = "progress.video.fast_retry.active", {
            "x": x, "y": y,
        }
        if remember:
            # 「永久自动」：本次参数写进全局设置并打开 auto，此后所有任务
            # 到条件直接自动开启（设置页也可单独调整）。
            set_fast_retry_config(
                auto=True, per_minute=x, minutes=y,
                interval_minutes=clamp_interval_minutes(cfg.interval_minutes),
            )
            logger.info(
                "[FastRetry] Global auto enabled via task %s (x=%d/min y=%dmin)",
                safe_log(task_id), x, y,
            )
    else:
        cfg.enabled = False
        # 用户手动关闭后，本轮任务不再被「自动模式」重新拉起；续传视为新一轮，
        # 会由 resume 的 reset 逻辑一并清零。
        cfg.auto_off = True
        cfg.auto = False
        cfg.chain_pending = False   # v8.4：手动关闭即停止自动接力
        cfg.chain_started_at = ""
        cfg.finished_reason = "disabled"
        msg_key, msg_params = "progress.video.fast_retry.disabled", {}

    try:
        tm.update_state()
    except Exception as e:  # 落盘失败不能假装成功
        logger.error(f"[FastRetry] persist failed for task %s: {e}", safe_log(task_id))
        raise HTTPException(status_code=500, detail="Failed to persist fast-retry state")

    # 运行中：额外推一条用户可见消息（pipeline 侧异步 emit，失败不影响功能）
    if pipeline is not None and pipeline.state is state:
        pipeline._emit_fast_retry(msg_key, msg_params)

    logger.info(
        "[FastRetry] Task %s: enabled=%s x=%d/min y=%dmin interval=%dmin remember=%s",
        safe_log(task_id), enabled, x, y, int(cfg.interval_minutes or 0), remember,
    )
    return {
        "ok": True,
        "task_id": task_id,
        "fast_retry": cfg.model_dump(),
        "fast_retry_settings": get_fast_retry_config(),
    }


@router.post("/api/tasks/{task_id}/long-task")
async def set_long_task(
    task_id: str,
    enabled: bool = Form(...),
    timeout_minutes: int = Form(0),
):
    """开关「长任务模式」（v8.3）。

    与「快速重试」的分工：快速重试改**节奏**（多久打一次），本模式改**总预算**
    （总共等多久）。开启后忙轨不再按次数封顶（默认 15 次），而是按累计等待时长
    封顶（``timeout_minutes``，默认 60 分钟），间隔与次数计算**全部不变**；
    明确不可重试的上游报错（401/403/404/400 参数类…）仍会立即返回最终结果。

    隔离性：只改任务状态里的 ``long_task`` 字段，不影响 ``fast_retry``，
    也不重启流水线；未开启时行为与 v8.2 完全一致。

    Args:
        task_id: 任务 id。
        enabled: True 开启 / False 关闭。
        timeout_minutes: 总预算分钟数（0 = 沿用当前值 / 默认 60；越界 422）。

    Returns:
        ``{"ok": True, "task_id": ..., "long_task": {...最新状态...}}``
    """
    from core.api.long_task import (
        LONG_TASK_MAX_MINUTES,
        LONG_TASK_MIN_MINUTES,
        clamp_timeout_minutes,
    )

    dir_name = helpers.find_dir_name(task_id)
    # 运行中优先复用流水线的 TaskManager（与 fast-retry 端点同一理由：
    # 另建实例读改写会把流水线刚写进去的进度冲掉）
    pipeline = app_state.active_pipelines.get(task_id)
    tm = pipeline.task_manager if pipeline is not None else TaskManager(task_id, dir_name=dir_name)
    state = tm.get_state() or tm.load()
    if not state:
        raise HTTPException(status_code=404, detail="Task not found")

    cfg = getattr(state, "long_task", None)
    if cfg is None:
        raise HTTPException(
            status_code=400, detail="Long task mode is not supported for this task"
        )
    # 图片任务没有视频提交忙轨，开了也没有意义（前端已按任务类型隐藏，这里兜底）
    _task_type = getattr(state, "task_type", "")
    _task_type = getattr(_task_type, "value", _task_type)   # 兼容 Enum
    if str(_task_type) == "image":
        raise HTTPException(
            status_code=400, detail=translate("long_task.not_supported", None)
        )

    if timeout_minutes and not (
        LONG_TASK_MIN_MINUTES <= timeout_minutes <= LONG_TASK_MAX_MINUTES
    ):
        raise HTTPException(status_code=422, detail=translate(
            "long_task.invalid_range", None,
            ymin=LONG_TASK_MIN_MINUTES, ymax=LONG_TASK_MAX_MINUTES,
        ))

    if enabled:
        cfg.enabled = True
        cfg.timeout_minutes = clamp_timeout_minutes(timeout_minutes or cfg.timeout_minutes)
        # 每次用户开启都从 0 开始计预算（避免「关掉再开」立刻到期）
        cfg.waited_s = 0.0
        cfg.started_at = ""
        cfg.finished_reason = ""
        cfg.last_reason = ""
        msg_key, msg_params = "progress.video.long_task.active", {
            "y": cfg.timeout_minutes,
        }
    else:
        cfg.enabled = False
        cfg.finished_reason = "disabled"
        msg_key, msg_params = "progress.video.long_task.disabled", {}

    try:
        tm.update_state()
    except Exception as e:
        logger.error("[LongTask] persist failed for task %s: %s", safe_log(task_id), e)
        raise HTTPException(status_code=500, detail="Failed to persist long-task state")

    if pipeline is not None and pipeline.state is state:
        pipeline._emit_long_task(msg_key, msg_params)

    logger.info(
        "[LongTask] Task %s: enabled=%s timeout=%dmin waited=%.0fs",
        safe_log(task_id), enabled, cfg.timeout_minutes, float(cfg.waited_s or 0.0),
    )
    return {"ok": True, "task_id": task_id, "long_task": cfg.model_dump()}


@router.post("/api/tasks/{task_id}/mode")
async def switch_task_mode(task_id: str, mode: str = Form(...)):
    """运行时切换执行模式（v6.0 手动模式）。

    ``mode=manual``（自动变手动）：
        - simple / simple_image 无检查点，返回 400；
        - 复用现有 stop 链路挂起流水线（pipeline.stop() → 下一安全点
          PipelineShutdown 正常落盘），落盘 ``enabled=true`` +
          ``current_checkpoint=最近完成边界`` + ``status=PENDING``；
        - 恢复后保持手动模式，在下一个命中检查点再次暂停（不主动切回则一直是手动）。

    ``mode=auto``（手动变自动，**切换即继续**）：
        - 清空 ``pause_points``（永不暂停）；
        - 若任务正暂停在检查点 → 立即走现有 resume 继续跑完。

    Args:
        mode: "auto" | "manual"。
    """
    if mode not in ("auto", "manual"):
        raise HTTPException(
            status_code=422,
            detail=translate("mode.invalid", None),
        )

    dir_name = helpers.find_dir_name(task_id)
    tm = TaskManager(task_id, dir_name=dir_name)
    state = tm.load()
    if not state:
        raise HTTPException(status_code=404, detail="Task not found")

    mc = state.manual_config
    # v7.0（issue #64）：任务级 UI 语言，供本次切换的落盘消息使用
    ui_lang = getattr(state, "ui_language", "") or "zh"

    if mode == "manual":
        # simple / simple_image 无检查点，不支持手动模式（PRD §4.3）
        if state.task_type in (TaskType.SIMPLE, TaskType.IMAGE):
            raise HTTPException(
                status_code=400,
                detail=translate("mode.manual_unsupported_task_type", ui_lang),
            )

        # 幂等：已是手动模式且处于暂停态 → 直接返回
        if mc.enabled and state.status == StepStatus.PENDING and mc.current_checkpoint:
            return {"ok": True, "task_id": task_id, "mode": "manual",
                    "current_checkpoint": mc.current_checkpoint, "changed": False}

        # 复用 stop 链路挂起流水线（若正在运行/排队）
        if task_id in app_state.active_pipelines:
            app_state.active_pipelines[task_id].stop()
        elif task_id in app_state._queued_tasks:
            logger.info("[Mode] Task %s queued, will skip on slot acquire",
                        safe_log(task_id))
        else:
            logger.info("[Mode] Task %s not running, marking manual only",
                        safe_log(task_id))

        # 计算当前检查点边界 + 落盘
        checkpoint = compute_current_checkpoint(state)
        mc.enabled = True
        if not mc.pause_points:
            mc.pause_points = list(ALL_CHECKPOINTS)  # 默认全部检查点暂停
        mc.current_checkpoint = checkpoint
        tm.update_state(
            status=StepStatus.PENDING,
            manual_config=mc,
            current_step=checkpoint or state.current_step,
            current_status="awaiting_user",
            current_message=(
                translate("mode.switched_to_manual_at", ui_lang, checkpoint=checkpoint)
                if checkpoint
                else translate("mode.switched_to_manual", ui_lang)
            ),
        )
        logger.info("[Mode] Task %s switched to manual (checkpoint=%s)",
                    safe_log(task_id), safe_log(checkpoint))
        return {"ok": True, "task_id": task_id, "mode": "manual",
                "current_checkpoint": checkpoint, "changed": True}

    # ── mode == "auto"：手动变自动，切换即继续 ──
    was_paused = mc.enabled and state.status == StepStatus.PENDING and bool(mc.current_checkpoint)
    mc.pause_points = []
    mc.current_checkpoint = ""
    tm.update_state(
        manual_config=mc,
        current_status="resumed",
        current_message=translate("mode.switched_to_auto", ui_lang),
    )
    logger.info("[Mode] Task %s switched to auto (was_paused=%s)",
                safe_log(task_id), was_paused)

    if was_paused:
        # 切换即继续：立即走现有 resume 逻辑跑完
        return await resume_task(task_id)

    return {"ok": True, "task_id": task_id, "mode": "auto", "changed": True}


@router.post("/api/tasks/sweep")
async def sweep_stale_tasks_endpoint(age_days: int = 7, protect: str = ""):
    """手动触发僵尸任务清理（v5.0 Batch 5 / 5.1，1.5 参数化）。

    清理工作区中状态文件超龄且非活跃的任务目录；活跃 pipeline 中的任务一律跳过。

    Args:
        age_days: 任务状态文件超龄阈值（天），默认 7
        protect: 额外保护的状态集合（逗号分隔，如 ``running,queued,pending``；
                 为空时使用默认保护集 ``{running, queued, pending}``；
                 传 ``none`` 表示仅保护活跃 pipeline，允许清理所有超龄静态任务）
    """
    from core.artifacts import _DEFAULT_PROTECT_STATUSES, sweep_stale_tasks

    # 活跃 pipeline 保护：即使状态文件超龄也不允许清理
    active_ids = set(app_state.active_pipelines.keys()) | set(app_state._queued_tasks)
    protect_set = set(_DEFAULT_PROTECT_STATUSES)
    if protect.strip():
        if protect.strip().lower() == "none":
            protect_set = set()
        else:
            protect_set = {
                StepStatus(s.strip()) for s in protect.split(",") if s.strip()
            }
    result = sweep_stale_tasks(age_days=age_days, protect_statuses=protect_set)
    result["swept"] = [d for d in result["swept"] if d not in active_ids]
    result["protected"] = result["protected"] + sorted(active_ids)
    logger.info(f"[Cleanup] Sweep finished: swept={result['swept']}, "
                f"protected={len(result['protected'])}, errors={len(result['errors'])}")
    return {"ok": True, **result}


@router.get("/api/concurrency")
async def get_concurrency_status():
    """返回当前并发控制状态：已用权重、上限、排队任务列表。"""
    running_tasks = []
    for tid, pl in app_state.active_pipelines.items():
        if tid not in app_state._queued_tasks:
            # 真正在运行的（已获取信号量）
            running_tasks.append({
                "task_id": tid,
                "type": getattr(pl, '_task_type', 'unknown'),
            })

    queued = [
        {"task_id": tid, "weight": w}
        for tid, w in app_state._queued_tasks.items()
    ]

    semaphore = app_state.get_semaphore()
    return {
        "ok": True,
        "max_weight": semaphore.max_weight,
        "current_weight": semaphore.current,
        "utilization": round(semaphore.utilization, 2),
        "running_count": len(running_tasks),
        "queued_count": len(queued),
        "queued_tasks": queued,
        "rate_limit_per_min": app_state.get_rate_limit(),
        "task_weights": {k.value: v for k, v in app_state.TASK_TYPE_WEIGHTS.items()},
    }
