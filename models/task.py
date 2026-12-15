"""
Agnes Video Generator v2.0 — 数据模型层

定义所有任务类型的数据结构：
- TaskType 枚举、VideoMode 枚举
- SubtitleStyle、AudioConfig 配置类
- BaseTaskState（共享字段）+ 三种任务子类
- 请求/响应模型
"""

from __future__ import annotations

import uuid
from enum import Enum
from typing import Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field, field_validator

# ═══════════════════════════════════════════════════
# 枚举
# ═══════════════════════════════════════════════════


class StepStatus(str, Enum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskType(str, Enum):
    SIMPLE = "simple"
    CREATIVE = "creative"
    MANUSCRIPT = "manuscript"
    ANCHOR = "anchor"
    IMAGE = "image"
    POETRY = "poetry"


class VideoMode(str, Enum):
    T2V = "t2v"
    I2V = "i2v"
    TI2VID = "ti2vid"
    KEYFRAMES = "keyframes"


# ═══════════════════════════════════════════════════
# 配置类
# ═══════════════════════════════════════════════════


class SubtitleStyle(BaseModel):
    """字幕样式配置（v3.0 Phase 2: 支持固定和 LLM 两种模式）"""

    font: str = "STHeitiMedium.ttc"
    color: str = "white"
    position: tuple = ("center", "bottom-80")
    fontsize: int = 48
    stroke_color: str = "black"
    stroke_width: int = 2
    bg_color: tuple = (0, 0, 0, 128)

    style_mode: str = "fixed"      # "fixed" | "llm"
    style_hints: str = ""          # 用户对 LLM 的样式偏好描述

    @field_validator("bg_color", mode="before")
    @classmethod
    def _coerce_bg_color(cls, v):
        if isinstance(v, tuple):
            return v
        if isinstance(v, str):
            if "@" in v:
                parts = v.split("@", 1)
                rgb = {"black": (0, 0, 0), "white": (255, 255, 255),
                       "red": (255, 0, 0), "blue": (0, 0, 255),
                       "yellow": (255, 255, 0)}.get(parts[0].strip().lower(), (0, 0, 0))
                return (*rgb, int(float(parts[1]) * 255))
            if v.lower() in ("none", "transparent", ""):
                return None
        return (0, 0, 0, 128)


class SubtitleConfig(BaseModel):
    """字幕配置（v3.0 从 AudioConfig 独立）"""

    enabled: bool = True
    style: SubtitleStyle = Field(default_factory=SubtitleStyle)
    # v2.0 字幕对齐：启用 edge_tts cues 精确时间线（False=回退 legacy 启发式）
    use_cue_timeline: bool = True
    # v2.0 路径 B：音频关但字幕开时，仍采集 cues（丢弃音频字节）；False=退回纯估算
    harvest_cues_when_audio_off: bool = True


class AudioConfig(BaseModel):
    """音频配置（TTS 语音，不再包含字幕样式）"""

    enabled: bool = True
    voice: str = "zh-CN-XiaoxiaoNeural"
    rate: str = "+0%"
    add_tashkeel: bool = False  # 阿拉伯语旁白自动加变音符号（harakat），提升 TTS 朗读准确度


class ManualConfig(BaseModel):
    """手动模式配置（v6.0）。

    enabled 时流水线在 pause_points 指定的检查点暂停，等待用户确认产物。
    运行中可随时在自动/手动间切换（POST /api/tasks/{id}/mode）：
    - 切手动：复用 stop 链路挂起，enabled=true + current_checkpoint 落盘；
    - 切自动：清空 pause_points（= 永不暂停），暂停中切自动立即继续跑完。
    """

    enabled: bool = False                 # 是否手动模式
    pause_points: list[str] = []          # 空 = 全部检查点暂停；清空 = 切回自动
    approved_checkpoints: list[str] = []  # 已确认的检查点（恢复执行时跳过暂停）
    modified_artifacts: list[str] = []    # 最近一次回填的产物 id（脏标记）
    current_checkpoint: str = ""          # 当前暂停/待展示的检查点（空 = 无暂停）
    timeout_minutes: int = 0              # 0 = 不超时
    # ── v7.6 外部素材模式 ──
    execution_mode: str = "auto"          # auto | manual | external（external 时 enabled=True）
    provider: str = ""                    # 外部工具 id（external 模式；首期仅 "jimeng"）
    audio_source: str = "project"         # project（本项目 TTS）| video（保留视频自带音轨）
    # v7.6 外部素材模式 · 字幕来源：narration（旁白，同现有逻辑）| dialogue（人物对白）
    subtitle_source: str = "narration"    # 仅 external 模式有意义；其余忽略

    @property
    def is_manual(self) -> bool:
        """手动模式 = enabled 且存在暂停点（pause_points 非空）。"""
        return self.enabled and bool(self.pause_points)


class FastRetryConfig(BaseModel):
    """快速重试模式（v7.7）：503 队列满时由用户主动开启的高频重试。

    背景：实测（2026-11-06）上游 503 ``video_queue_full`` 阶段**不会触发 429**
    （单 Key 连打 26 次零限流），且被拒请求不建任务、不消耗渲染配额。因此
    在队列饱和时段，提高探测频率是安全且有效的（更早捕获空位）。此前忙轨
    固定 30–60s 间隔对多 Key 无任何加速，用户只能干等。

    状态机（字段全部有默认值，旧 task_state.json 加载自动补齐）::

        available=False → 连续 2 次忙信号（503/队列满）后 available=True
        v8.0 自动分支：设置页开启「自动快速重试」且本任务未手动关过
                      → enabled=True, auto=True（不需要用户点开关）
        available=True + 用户开启 → enabled=True, started_at=now
        enabled=True 且未超时 → 每次忙信号按 60/per_minute 秒连打
        提交成功 → enabled=False, finished_reason="success"
        到达 minutes 分钟 → enabled=False, finished_reason="expired"
        用户关闭 → enabled=False, finished_reason="disabled"

    与项目既有两轨重试的关系：**只替换忙轨的等待节奏**，不改判定、不改次数
    上限、不改令牌桶配置。快速模式期间不消耗常规忙轨次数（否则 15 次额度
    会在 y 分钟内被烧光），到期后原样回到常规忙轨继续。

    v8.0 新增两个字段用于「自动模式」的可观测性：
    - ``auto``：本次快速模式是自动触发的（展示「自动」标记，参数来自全局设置）；
    - ``auto_off``：用户在本任务内手动关过 → 本轮不再自动开启（避免「关了又
      自己打开」）；续传视为新一轮，由 resume 一并清零。
    """

    available: bool = False            # 连续 2 次忙信号后置 True（前端据此显示开关）
    enabled: bool = False              # 用户已开启
    per_minute: int = 30               # 每分钟重试次数 x（1–120）
    minutes: int = 3                   # 持续分钟数 y（1–30）
    consecutive_busy: int = 0          # 连续忙信号计数（提交成功后清零）
    attempts: int = 0                  # 快速模式期间已发出的请求次数（含成功那跳）
    started_at: str = ""               # 开启时刻（本地 ISO，与 created_at 同格式）
    finished_reason: str = ""          # "" | success | expired | disabled
    auto: bool = False                 # v8.0：本次由全局设置自动开启
    auto_off: bool = False             # v8.0：本任务内用户手动关过 → 不再自动开启
    # ── v8.4：两轮之间的自动接力 ──
    # 一轮到期后回到常规忙轨，累计重试 interval_minutes 分钟后自动再开一轮
    # （直到提交成功 / 用户手动关闭 / 长任务预算耗尽）。
    interval_minutes: int = 5          # 两轮间隔 X（1–60 分钟）
    chain_pending: bool = False        # 上一轮到期后处于「等待接力」状态
    chain_started_at: str = ""         # 到期时刻（本地 ISO，用于判定 X 分钟是否已到）
    rounds: int = 0                    # 已自动接力的轮次（面板展示「第 N 轮」）

    @property
    def interval_seconds(self) -> float:
        """快速模式的两次请求间隔（秒），下限 0.5s 防止除零/打爆。"""
        per_minute = max(1, int(self.per_minute or 1))
        return max(0.5, 60.0 / per_minute)


class LongTaskConfig(BaseModel):
    """长任务模式（v8.3）：把忙轨的「次数封顶」换成「累计等待时长封顶」。

    与 ``FastRetryConfig`` 的分工：快速重试改**节奏**（多久打一次），本配置改
    **预算**（总共等多久）。两者可同时开启，互不覆盖。

    预算口径是**累计忙轨等待秒数**（`waited_s`），不是墙钟：视频渲染、分镜、TTS、
    拼接等时间不计入，多段流水线跨段累计（一个任务一份预算）。到期后回到既有
    失败路径（队列满 / 上游忙最终结果），不改变任何间隔与次数计算。

    状态机（字段全部有默认值，旧 task_state.json 加载自动补齐）::

        enabled=True → 每次忙信号累计 waited_s（不超过 timeout_minutes × 60）
        累计耗尽 → enabled=False, finished_reason="expired"
        任务成功 → finished_reason="success"（预算不再消耗）
        不可重试错误 → enabled=False, finished_reason="non_retryable"
        用户关闭 → enabled=False, finished_reason="disabled"
    """

    enabled: bool = False                # 用户已开启长任务模式
    timeout_minutes: int = 60            # 总预算（5–480 分钟，默认 1 小时）
    waited_s: float = 0.0                # 累计忙轨等待秒数（跨段累计）
    started_at: str = ""                 # 首次忙信号时刻（展示/排查用）
    finished_reason: str = ""            # "" | expired | success | non_retryable | disabled
    last_reason: str = ""                # 最近一次终态的分类 reason（error_taxonomy）

    @property
    def budget_s(self) -> float:
        """预算秒数（分钟 × 60，非法值回落 ``LONG_TASK_DEFAULT_MINUTES``）。"""
        # 惰性导入：models 层不依赖 core.api，但默认值必须只有一处（core.api.long_task）
        from core.api.long_task import LONG_TASK_DEFAULT_MINUTES

        minutes = int(self.timeout_minutes or 0)
        if minutes <= 0:
            minutes = LONG_TASK_DEFAULT_MINUTES
        return float(minutes * 60)

    @property
    def remaining_s(self) -> float:
        """剩余预算秒数（可能为 0）。"""
        return max(0.0, self.budget_s - float(self.waited_s or 0.0))


# ═══════════════════════════════════════════════════
# 子结构模型
# ═══════════════════════════════════════════════════


class ManuscriptParagraph(BaseModel):
    """稿件段落（类型 3 专用）"""

    index: int
    text: str
    scene_prompt: str = ""
    same_scene_as_prev: bool = False
    video_id: str = ""
    video_file: str = ""
    narration_audio: str = ""
    subtitle_srt: str = ""
    final_clip: str = ""


class SceneTask(BaseModel):
    """场景任务（类型 2 专用，v2.0 新增旁白/音频/字幕字段）"""

    index: int
    status: StepStatus = StepStatus.PENDING
    # v4.0 重构：场景视频 prompt（链式/循环模式下用作 i2v/t2v 主提示词）
    scene_prompt: str = ""
    end_frame_prompt: str = ""
    end_frame_file: str = ""
    # v8.1 路径 K：本段首帧静帧（由人物板+风格板+上一镜尾帧+本段内容图 i2i 生成）
    first_frame_file: str = ""
    video_id: str = ""
    video_status: StepStatus = StepStatus.PENDING
    video_file: str = ""
    # v2.0 新增
    narration_text: str = ""
    # v7.6 外部素材模式 · 对白字幕来源：编剧阶段逐场景生成的人物对白
    # （仅 external + subtitle_source == "dialogue" 时填充；为空则字幕回退旁白）
    dialogue: str = ""
    narration_audio: str = ""
    subtitle_srt: str = ""
    final_clip: str = ""
    # v3.x 新增：每个场景独立时长
    duration: int = 5
    # v8.1：逐场景多参考图（顺序即提示词里的 <Picture N>，由各流水线填充）
    ref_images: List[str] = Field(default_factory=list)


# ═══════════════════════════════════════════════════
# 任务状态模型
# ═══════════════════════════════════════════════════


class BaseTaskState(BaseModel):
    """所有任务共享的基础字段（抽象父类）"""

    task_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    creative_name: str = ""
    task_type: TaskType
    status: StepStatus = StepStatus.PENDING
    video_width: int = 1280
    video_height: int = 720
    final_video_file: str = ""

    # 实时进度（轮询模式：pipeline _emit 时更新，前端通过 GET /api/tasks/{id} 读取）
    # ── v8.4：档位快照（Agnes 免费档 / Infistar 付费档）──
    # 创建任务时写入，进度页与任务列表据此标注「这一单走的是哪档、哪个模型」。
    # 旧 task_state.json 缺字段时为空串，前端按「未标注」处理（不回填当前档位，
    # 否则历史任务会被误标成后来才切的档）。
    lane: str = ""
    lane_model: str = ""
    # v8.5：三类各自可能走不同供应商，逐类快照（历史任务为空 → 前端按未标注处理）
    providers: dict = Field(default_factory=dict)
    # v8.6：三类实际使用的模型快照（{"text": ..., "image": ..., "video": ...}）。
    # 与 lane/providers 同批写入，供进度页与「诊断信息」报告标注「这一单用了哪些模型」；
    # 历史任务为空 dict（不回填当前选择，否则会把后来切换的模型标到旧任务上）。
    models: dict = Field(default_factory=dict)

    current_step: str = ""        # 当前步骤 key，如 "story"、"video_gen"
    current_status: str = ""      # "running" | "completed" | "failed"
    current_progress: float = 0.0  # 0.0 ~ 1.0
    current_message: str = ""     # 人类可读消息

    # ── v7.0：结构化消息（后端给 key + 参数，前端用自己的 22 语言 i18n 渲染）──
    # 背景：``current_message`` 由后端按 zh/en 双基线译好整句下发，其余 20 语言
    # 只能回退 zh——用户切到日语/阿拉伯语界面时看到的仍是中文句。改为同时下发
    # i18n key 与插值参数：前端命中 key 就用前端 22 语言文案渲染，未命中（旧版
    # 前端 / 未覆盖的 key）时回退 ``current_message``，行为与升级前一致。
    # 范例：manual_config.current_checkpoint 就是「后端给标识、前端映射文案」。
    current_message_key: str = ""
    current_message_params: dict = Field(default_factory=dict)

    # ── v6.2.2：完整异常 traceback（诊断端点/前端反馈报告暴露，定位环境级异常如 [WinError 2]）──
    # 流水线通用异常捕获时用 traceback.format_exc() 落盘，供用户无需翻服务端控制台即可
    # 复制完整报错到 issue。默认空串，保证旧 task_state.json 加载向后兼容。
    error_traceback: str = ""

    # ── v5.0 Batch 3（S4）：音频/字幕配置上提为共享字段 ──
    # Creative/Manuscript/Anchor/Poetry 统一继承，消除子类重复声明与
    # multi_scene.py 中的 hasattr 探测。旧 JSON 缺字段时自动取默认值（向后兼容）。
    audio_config: AudioConfig = Field(default_factory=AudioConfig)
    subtitle_config: SubtitleConfig = Field(default_factory=SubtitleConfig)

    # ── v6.0：手动模式配置（默认自动模式，向后兼容）──
    manual_config: ManualConfig = Field(default_factory=ManualConfig)

    # ── v7.7：快速重试模式（默认关闭；旧 JSON 缺字段自动补默认）──
    # 只在视频提交连续遇到 2 次忙信号（503 / 队列满）后才 available=True，
    # 由用户在进度页显式开启，不影响未开启时的任何既有重试行为。
    fast_retry: FastRetryConfig = Field(default_factory=FastRetryConfig)

    # ── v8.3：长任务模式（默认关闭；旧 JSON 缺字段自动补默认）──
    # 与快速重试相互独立：快速重试改「节奏」，本配置改「总预算」（累计忙轨等待时长）。
    # 默认关闭 = 行为与 v8.2 完全一致。
    long_task: LongTaskConfig = Field(default_factory=LongTaskConfig)

    # ── v7.8：视频任务 → 提交 Key 指纹（进程重启后仍能找回轮询用的 Key）──
    # 实测（2026-11-06）：上游视频任务按「账号/Key」隔离，同一 video_id 用
    # 别的 Key 查一律 404。此前绑定只存在内存 dict ``_task_keys``，服务重启或
    # resume 后丢失，轮询会随机挑一把 Key → 404 → 被当成「入库延迟」无限容忍
    # → 白等 30 分钟后超时。这里只存 sha256(Key)[:16] 指纹，不存明文。
    video_key_hints: dict[str, str] = Field(default_factory=dict)

    # ── v8.1：人物板 / 风格板（多参考图三档槽位模型的系统图）──
    # 用户上传则直接写入，否则由流水线生成；空列表表示该任务没有这块板。
    # 合并顺序（人物 → 风格 → 衔接 → 本段内容）见 core/pipelines/ref_slots.py。
    character_plate: List[str] = Field(default_factory=list)
    style_plate: List[str] = Field(default_factory=list)

    # ── v6.1 二期：任务时间戳（诊断端点时间窗口匹配兜底用）──
    # 默认值保证旧 task_state.json 加载时向后兼容（无字段 → 自动补齐）。
    created_at: str = ""
    updated_at: str = ""

    # ── v7.0：任务创建时的前端 UI 语言（后端 i18n 用）──
    # 背景（GitHub issue #64）：``utils/network.py::describe_network_error`` 等
    # 后端生成的用户可见消息此前硬编码中文，英文/日文等 UI 用户也照看不误，
    # 引发误判。此字段在任务创建端点里从 ``X-Agnes-UI-Lang`` 请求头（或
    # ``ui_language`` 表单字段）提取并归一到 ``core.i18n_backend.SUPPORTED_UI_LANGS``
    # 里的 2 字母代码；异步 Pipeline 里通过 ``self._state.ui_language`` 读取，
    # 保证任务全生命周期用同一语言发消息（即便用户中途切了 UI 语言）。
    # 旧 task_state.json 缺此字段时 Pydantic 自动补默认 ``zh``，向后兼容。
    ui_language: str = "zh"


class SimpleVideoTask(BaseTaskState):
    """简单视频任务（类型 1）

    用户直接输入 prompt，选择模式/时长/分辨率，调用 Agnes Video API 生成单个视频。
    """

    task_type: Literal[TaskType.SIMPLE] = TaskType.SIMPLE

    prompt: str = ""
    mode: VideoMode = VideoMode.T2V
    # ── 旧字段（历史任务兼容，勿删）──
    # 单参考图 / 尾帧：v8.0 之前前端只支持各传 1 张，历史 task.json 里仍是这两个字段。
    reference_image: str = ""
    end_frame_image: str = ""
    # ── v8.0：对齐官方最新接口新增能力（全部带默认值，旧任务反序列化自动补齐）──
    # reference 模式：多图参考（Flash ≤5 / 2.5 ≤8）
    reference_images: List[str] = Field(default_factory=list)
    # keyframe 模式：原生首帧 / 尾帧（各自可选，至少一个）
    first_frame_image: str = ""
    last_frame_image: str = ""
    # reference 模式：参考音频公开 URL（Flash ≤3 段）
    reference_audio_urls: List[str] = Field(default_factory=list)
    duration: int = 5
    # v6.2：2.5 系列模型分辨率档位（官方 720P/1080P/1K/2K，默认 720P）
    video_size: str = "720P"
    seed: Optional[int] = None
    negative_prompt: Optional[str] = None
    system_prompt: str = ""
    video_id: str = ""


class CreativeVideoTask(BaseTaskState):
    """创意长视频任务（类型 2）

    保持现有 TaskState 全部字段向后兼容，v2.0 新增音频/字幕配置和旁白列表。
    """

    task_type: Literal[TaskType.CREATIVE] = TaskType.CREATIVE

    # ── 现有字段（保持兼容）──
    idea: str = ""
    style: str = ""
    chaining_mode: str = "none"
    video_duration: int = 5  # 兜底默认值，实际场景时长由 SceneTask.duration 控制

    # ── v3.x 场景配置（替代 user_requirement）──
    duration_source: str = "manual"  # "manual" | "prompt" — 场景数和时长来源
    scene_count: int = 3
    uniform_duration: bool = True
    scene_durations: List[int] = Field(default_factory=lambda: [5, 5, 5])

    # ── 向后兼容（已废弃，保留以兼容旧数据）──
    user_requirement: str = ""

    reference_image: str = ""
    end_frame_images: List[str] = Field(default_factory=list)
    use_custom_end_frames: bool = False
    generate_end_frames_from_ref: bool = True  # i2i 尾帧优化后默认开启

    # ── v5.0 优化 5：用户上传分镜场景图（按场景顺序存储参考图路径）──
    # 某场景存在用户图时，视频生成以用户图为参考（跳过该场景的 AI 分镜图生成）。
    # v8.1 起只读兼容：新任务的逐场景多图写在 ``scene_reference_images_map``，
    # 旧字段在 ``_build_reference_images`` 阶段幂等迁移一次后不再写入。
    scene_reference_images: List[str] = Field(default_factory=list)
    # v8.1：逐场景多图（key = 场景 index 字符串，value 为该场景参考图列表）
    scene_reference_images_map: Dict[str, List[str]] = Field(default_factory=dict)
    # v8.1：用户上传的风格板（≤2）；空 = 由 style 文本生成 style_plate.png
    style_images: List[str] = Field(default_factory=list)

    # ── v3.x 场景配置步骤 ──
    step_scene_config: StepStatus = StepStatus.PENDING

    step_story: StepStatus = StepStatus.PENDING
    story_file: str = ""

    step_character_ref: StepStatus = StepStatus.PENDING
    character_ref_prompt: str = ""
    character_ref_file: str = ""
    character_appearance: str = ""  # i2i 尾帧一致性：角色外观文本持久化（批次3）

    step_script: StepStatus = StepStatus.PENDING
    script_file: str = ""

    step_end_frame_prompts: StepStatus = StepStatus.PENDING
    end_frame_prompts_file: str = ""

    step_image_analysis: StepStatus = StepStatus.PENDING
    image_analysis_file: str = ""

    step_end_frame_generation: StepStatus = StepStatus.PENDING
    pregenerated_end_frames: dict = Field(default_factory=dict)

    scenes: List[SceneTask] = Field(default_factory=list)

    # v4.0 重构：MultiScenePipeline 规范步骤字段
    step_build_scenes: StepStatus = StepStatus.PENDING
    step_reference_images: StepStatus = StepStatus.PENDING
    step_video_generation: StepStatus = StepStatus.PENDING

    # ── v2.0 新增：音频 + 字幕 ──
    step_audio_subtitle: StepStatus = StepStatus.PENDING
    narrations: List[str] = Field(default_factory=list)

    # ── v3.0 拆分：音频和字幕后向兼容字段 ──
    step_audio: StepStatus = StepStatus.PENDING
    step_subtitle: StepStatus = StepStatus.PENDING
    subtitle_styles_path: str = ""      # LLM 样式 JSON 路径（Phase 2）

    step_concatenation: StepStatus = StepStatus.PENDING

    # ── 辅助方法（保持向后兼容）──

    def all_scenes_completed(self) -> bool:
        return all(s.status == StepStatus.COMPLETED for s in self.scenes)

    def all_videos_completed(self) -> bool:
        return all(s.video_status == StepStatus.COMPLETED for s in self.scenes)

    def get_pending_scenes(self) -> List[SceneTask]:
        return [s for s in self.scenes if s.status != StepStatus.COMPLETED]

    def get_pending_videos(self) -> List[SceneTask]:
        return [s for s in self.scenes if s.video_status != StepStatus.COMPLETED]


class ManuscriptVideoTask(BaseTaskState):
    """稿件长视频任务（类型 3）

    用户粘贴长文本 → 按朗读时间拆段 → 每段生成视频 prompt → 视频生成 → TTS+字幕 → 拼接。
    """

    task_type: Literal[TaskType.MANUSCRIPT] = TaskType.MANUSCRIPT

    manuscript_text: str = ""
    style: str = ""  # 可选画面风格描述，传给场景 prompt 生成（默认空，保持旧行为）
    # PR #33 吸收：逐段参考图，{段落 index(str): [本地图片路径, ...]}
    # 一张图可服务多个段落（reference_images_map 按 index 显式映射），用于 i2v 引导画面
    reference_images: Dict[str, List[str]] = Field(default_factory=dict)
    # ── v8.1：人物板 / 风格板上传（各 ≤2），空 = 由流水线按正文生成 ──
    character_images: List[str] = Field(default_factory=list)
    style_images: List[str] = Field(default_factory=list)
    # v8.1：分镜衔接开关（默认关）。关闭 = 路径 R（每段 images[] 锁人物+风格）；
    # 打开 = 路径 K（逐段先画首尾帧，视频只提交这两张静帧）。
    link_shots: bool = False
    # v8.1：拆段后暂停等用户逐段补图（默认关，避免用户以为卡死）
    pause_for_scene_refs: bool = False
    paragraphs: List[ManuscriptParagraph] = Field(default_factory=list)
    # v4.0 重构：通用场景列表（由 _build_scenes 填充，供模板与下游步骤引用）
    scenes: List[SceneTask] = Field(default_factory=list)
    video_duration: int = 10

    combined_audio: str = ""
    combined_subtitle: str = ""
    subtitle_styles_path: str = ""      # LLM 样式 JSON 路径（Phase 2）

    step_split: StepStatus = StepStatus.PENDING
    step_scene_prompts: StepStatus = StepStatus.PENDING
    # v4.0 重构：MultiScenePipeline 规范步骤字段
    step_build_scenes: StepStatus = StepStatus.PENDING
    step_reference_images: StepStatus = StepStatus.PENDING
    step_video_generation: StepStatus = StepStatus.PENDING
    step_audio_subtitle: StepStatus = StepStatus.PENDING
    step_audio: StepStatus = StepStatus.PENDING
    step_subtitle: StepStatus = StepStatus.PENDING
    step_concatenation: StepStatus = StepStatus.PENDING


class AnchorVideoTask(BaseTaskState):
    """数字人口播任务（类型 4 / Phase 3）

    用户提供主播形象 prompt 和口播稿件，系统生成主播形象图片，
    按朗读时长将稿件拆段（5-12 秒/段），每段生成不同动作的 i2v
    视频片段，配合 TTS 读稿音频和字幕，拼接合成最终视频。
    （v3.1 方案 B：分段生成 + 口型近似匹配）

    audio_source 支持两种模式：
      - "post_stitch": 生成一段短 i2v 视频循环 + TTS 后拼接音频（音频可控，嘴型较难匹配）
      - "model": 交由视频模型自身生成音频（音频由模型控制，效果不可控）
    """

    task_type: Literal[TaskType.ANCHOR] = TaskType.ANCHOR

    # 用户输入
    anchor_prompt: str = ""
    # v8.1：多参考图。第 1 张 = 数字人形象，其余 = 服饰/场景辅助参考。
    # 旧 ``anchor_reference_image``（str）保留为「首图」兼容读路径。
    anchor_reference_image: str = ""
    anchor_reference_images: List[str] = Field(default_factory=list)
    script_text: str = ""

    # 配置
    audio_source: str = "post_stitch"  # "post_stitch" | "model"

    # 步骤状态
    step_generate_anchor: StepStatus = StepStatus.PENDING
    step_split: StepStatus = StepStatus.PENDING
    step_clip_prompts: StepStatus = StepStatus.PENDING
    step_clip_generation: StepStatus = StepStatus.PENDING
    # v4.0 重构：MultiScenePipeline 规范步骤字段
    step_build_scenes: StepStatus = StepStatus.PENDING
    step_reference_images: StepStatus = StepStatus.PENDING
    step_video_generation: StepStatus = StepStatus.PENDING
    step_audio: StepStatus = StepStatus.PENDING
    step_subtitle: StepStatus = StepStatus.PENDING
    step_concatenation: StepStatus = StepStatus.PENDING

    # 产物
    anchor_image_url: str = ""
    anchor_image_path: str = ""
    paragraphs: List[ManuscriptParagraph] = Field(default_factory=list)
    # v4.0 重构：通用场景列表（单段 clip，由 _build_scenes 填充，供模板与下游步骤引用）
    scenes: List[SceneTask] = Field(default_factory=list)
    combined_audio: str = ""
    combined_subtitle: str = ""
    subtitle_styles_path: str = ""
    final_video_path: str = ""


class PoetryVideoTask(BaseTaskState):
    """诗词视频任务（类型 6 / v4.0 Phase 5）

    用户提供古诗原文，LLM 依据诗歌意境与用户指定的总时长、分镜数
    拆分为若干场景（每段含朗诵文案 + 视频 prompt）。用户可可选提供
    逐段分镜 prompt（覆盖 LLM 生成）。逐段生成视频后拼接，叠加 TTS
    朗诵配音与通用诗歌字幕。
    """

    task_type: Literal[TaskType.POETRY] = TaskType.POETRY

    # 用户输入
    poem_text: str = ""
    # 可选：用户手动输入的分镜 prompt，按场景顺序每项一个；
    # 留空或某场景缺省时由 LLM 根据古诗生成。
    user_scene_prompts: List[str] = Field(default_factory=list)
    # 视觉风格（与创意视频保持一致，传入 LLM 分镜拆分）；留空时由编剧层给中性默认
    style: str = ""
    # ── v8.1：人物板 / 风格板上传（各 ≤2）+ 句间衔接开关 ──
    character_images: List[str] = Field(default_factory=list)
    style_images: List[str] = Field(default_factory=list)
    link_shots: bool = False
    # v8.1：逐句内容图 {句 index(str): [本地图片路径, ...]}
    scene_reference_images: Dict[str, List[str]] = Field(default_factory=dict)

    # 配置（分辨率等参数与创意视频保持一致）
    video_width: int = 768
    video_height: int = 1152
    # 默认总时长（秒），仅作 LLM 拆分节奏参考与「提取」模式均分兜底。
    video_duration: int = 30

    # ── v3.x 场景配置（与创意视频完全一致）──
    # 场景数与时长来源："manual"=用户指定 / "prompt"=从古诗+分镜描述提取
    duration_source: str = "manual"
    # 期望分镜数（与创意视频一致：默认 3，范围 1-30；提取模式忽略此值）
    scene_count: int = 3
    # 各场景时长是否统一（统一=每场景 uniform_duration 秒；独立=scene_durations 逐场景）
    uniform_duration: bool = True
    scene_durations: List[int] = Field(default_factory=lambda: [5, 5, 5])

    # v4.0 重构：MultiScenePipeline 规范步骤字段
    scenes: List[SceneTask] = Field(default_factory=list)
    step_build_scenes: StepStatus = StepStatus.PENDING
    step_reference_images: StepStatus = StepStatus.PENDING
    step_video_generation: StepStatus = StepStatus.PENDING
    step_audio: StepStatus = StepStatus.PENDING
    step_subtitle: StepStatus = StepStatus.PENDING
    step_concatenation: StepStatus = StepStatus.PENDING

    # 产物
    combined_audio: str = ""
    combined_subtitle: str = ""
    subtitle_styles_path: str = ""


class SimpleImageTask(BaseTaskState):
    """简单图片任务（类型 5）

    用户输入 prompt 和尺寸，直调 Agnes Image API 生成单张图片，
    在 working_dir 中建任务并保存结果。
    """

    task_type: Literal[TaskType.IMAGE] = TaskType.IMAGE

    prompt: str = ""
    size: str = "1024x1024"
    negative_prompt: str = ""
    system_prompt: str = ""
    # v8.1：i2i 参考图（多张，顺序即 upstream extra_body.image 数组顺序）
    reference_images: List[str] = Field(default_factory=list)


# ═══════════════════════════════════════════════════
# 联合类型 + 反序列化工厂
# ═══════════════════════════════════════════════════

AnyTaskState = Union[SimpleVideoTask, CreativeVideoTask, ManuscriptVideoTask, AnchorVideoTask, PoetryVideoTask, SimpleImageTask]

# 用于 TaskManager.load()：根据 task_type 字段选择正确的模型类
_TASK_TYPE_MAP: dict[str, type[BaseTaskState]] = {
    TaskType.SIMPLE: SimpleVideoTask,
    TaskType.CREATIVE: CreativeVideoTask,
    TaskType.MANUSCRIPT: ManuscriptVideoTask,
    TaskType.ANCHOR: AnchorVideoTask,
    TaskType.POETRY: PoetryVideoTask,
    TaskType.IMAGE: SimpleImageTask,
}


def parse_task_state(data: dict) -> BaseTaskState:
    """根据 task_type 字段反序列化为正确的任务子类。

    向后兼容：如果 data 中没有 task_type 字段，默认视为 CREATIVE 类型（D6 决策）。
    """
    task_type_str = data.get("task_type", TaskType.CREATIVE)
    model_cls = _TASK_TYPE_MAP.get(task_type_str, CreativeVideoTask)
    return model_cls(**data)


# ═══════════════════════════════════════════════════
# 请求模型
# ═══════════════════════════════════════════════════


class CreateSimpleTaskRequest(BaseModel):
    """创建简单视频任务的请求体"""

    prompt: str
    mode: str = "t2v"
    duration: int = 5
    video_width: int = 768
    video_height: int = 1152
    seed: Optional[int] = None
    negative_prompt: Optional[str] = None
    system_prompt: str = ""


class CreateCreativeTaskRequest(BaseModel):
    """创建创意长视频任务的请求体"""

    idea: str
    style: str = ""
    chaining_mode: str = "keyframes"
    video_width: int = 768
    video_height: int = 1152

    # ── 场景配置 ──
    duration_source: str = "manual"  # "manual" | "prompt"
    scene_count: int = 3
    uniform_duration: bool = True
    scene_durations: List[int] = Field(default_factory=lambda: [5, 5, 5])

    audio_config: Optional[AudioConfig] = None
    subtitle_config: Optional[SubtitleConfig] = None


class CreateManuscriptTaskRequest(BaseModel):
    """创建稿件长视频任务的请求体"""

    manuscript_text: str
    video_width: int = 768
    video_height: int = 1152
    video_duration: int = 10
    audio_config: Optional[AudioConfig] = None
    subtitle_config: Optional[SubtitleConfig] = None


class CreateAnchorTaskRequest(BaseModel):
    """创建数字人口播任务的请求体"""

    anchor_prompt: str = ""
    anchor_reference_image: str = ""
    script_text: str
    video_width: int = 768
    video_height: int = 1344
    audio_config: Optional[AudioConfig] = None
    subtitle_config: Optional[SubtitleConfig] = None


class CreateSimpleImageTaskRequest(BaseModel):
    """创建简单图片任务的请求体"""

    prompt: str
    size: str = "1024x1024"
    negative_prompt: Optional[str] = None
    system_prompt: str = ""


# ═══════════════════════════════════════════════════
# 响应模型
# ═══════════════════════════════════════════════════


class TaskResponse(BaseModel):
    task_id: str
    status: str
    progress: float = 0.0
    message: str = ""
    final_video_url: str = ""


class WSMessage(BaseModel):
    type: str
    task_id: str = ""
    step: str = ""
    status: str = ""
    message: str = ""
    progress: float = 0.0
    data: dict = Field(default_factory=dict)


# ═══════════════════════════════════════════════════
# 向后兼容别名（Batch B/C 迁移完成后移除）
# ═══════════════════════════════════════════════════

# 旧代码中 TaskState 等同于 CreativeVideoTask（D6）
TaskState = CreativeVideoTask

# 旧请求模型映射到新的创意视频请求
CreateTaskRequest = CreateCreativeTaskRequest
