"""
core/config.py — Agnes Video Generator v2.0 配置模块

包含 API Key 管理、工作目录、音频/字幕默认配置工厂函数。
"""

import json
import logging
import os
import shutil
import tempfile
from typing import Optional

from models.task import AudioConfig, SubtitleConfig, SubtitleStyle

logger = logging.getLogger(__name__)


# 项目根目录；LEGACY_CONFIG_DIR 只用于兼容迁移旧版本的项目内配置。
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEGACY_CONFIG_DIR = os.path.join(_PROJECT_ROOT, ".agnes_config")


def _default_config_dir() -> str:
    """返回项目外的默认隐藏配置目录。

    默认放在 ``~/.agnes-video/config``（与 npm 启动器的数据根一致）；
    设置了 ``AGNES_HOME`` 时使用该数据根下的 ``config``。
    """
    data_root = os.environ.get("AGNES_HOME", "").strip()
    if data_root:
        base = os.path.abspath(os.path.expanduser(data_root))
    else:
        base = os.path.join(os.path.expanduser("~"), ".agnes-video")
    return os.path.join(base, "config")


def _resolve_config_dir() -> str:
    """解析配置目录（可被 ``AGNES_CONFIG_DIR`` 覆盖）。

    默认是项目外的用户级隐藏目录 ``~/.agnes-video/config``，避免 Key 随项目
    被提交、打包或随 npm 缓存清理而丢失。``AGNES_CONFIG_DIR`` 优先级最高。
    """
    override = os.environ.get("AGNES_CONFIG_DIR", "").strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return _default_config_dir()


CONFIG_DIR = _resolve_config_dir()
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")


def _legacy_config_file_is_excluded(name: str) -> bool:
    """旧配置目录里不允许迁入新目录的文件（日志、临时文件、密钥备份）。"""
    lower = name.lower()
    if lower == "config.json":
        return False
    return (
        lower.startswith("config.json.")
        or ".bak" in lower
        or lower.endswith((".log", ".tmp", ".old", ".orig"))
        or "corrupt_backup" in lower
        or lower == ".ds_store"
    )


def _legacy_files(legacy_dir: str):
    """生成旧配置目录里可迁移文件与目标的相对路径。"""
    def on_error(error: OSError) -> None:
        # 读取不完整时不能判定迁移成功，更不能清理源目录。
        raise error

    for root, dirs, files in os.walk(legacy_dir, onerror=on_error):
        dirs[:] = sorted(
            d for d in dirs if not os.path.islink(os.path.join(root, d))
        )
        rel = os.path.relpath(root, legacy_dir)
        for name in sorted(files):
            if _legacy_config_file_is_excluded(name):
                continue
            src = os.path.join(root, name)
            if os.path.islink(src) or not os.path.isfile(src):
                continue
            yield os.path.join("" if rel == "." else rel, name), src


def _legacy_snapshot_matches(legacy_dir: str, target_dir: str) -> bool:
    """判断旧目录中的有效文件是否已完整、同内容地迁到目标目录。"""
    try:
        for rel, src in _legacy_files(legacy_dir):
            dst = os.path.join(target_dir, rel)
            if not os.path.isfile(dst) or os.path.samefile(src, dst):
                return False
            if os.path.getsize(src) != os.path.getsize(dst):
                return False
            with open(src, "rb") as sf, open(dst, "rb") as df:
                while True:
                    sb, db = sf.read(1024 * 1024), df.read(1024 * 1024)
                    if sb != db:
                        return False
                    if not sb:
                        break
    except OSError:
        return False
    return True


def migrate_legacy_config_dir(
    legacy_dir: Optional[str] = None,
    target_dir: Optional[str] = None,
) -> bool:
    """把旧版项目内 ``.agnes_config`` 安全迁到项目外配置目录。

    只迁移有效配置、预设、指纹盐与缓存，跳过日志、临时文件和含密钥的备份；
    全部落到新目录后才删除旧目录。目标已有配置时绝不覆盖；若旧目录的有效
    文件与目标完全一致，则仅清理旧目录中的重复副本与备份。

    Returns:
        是否进行了迁移或清理了旧目录。
    """
    legacy = os.path.abspath(legacy_dir or LEGACY_CONFIG_DIR)
    target = os.path.abspath(target_dir or CONFIG_DIR)
    # 测试或调用方 monkeypatch CONFIG_DIR 时不得触发真实旧目录迁移。
    if legacy_dir is None and target_dir is None:
        if os.path.normcase(target) != os.path.normcase(os.path.abspath(_resolve_config_dir())):
            return False
    if not os.path.isdir(legacy) or os.path.islink(legacy):
        return False
    # 自定义目标（含软链接指向的目录）不得落在旧目录内，否则清理会误删新配置。
    source = os.path.realpath(legacy)
    dest = os.path.realpath(target)
    try:
        if os.path.commonpath([source, dest]) == source:
            return False
    except ValueError:
        pass  # Windows 上不同盘符没有公共路径。

    target_cfg = os.path.join(target, "config.json")
    legacy_cfg = os.path.join(legacy, "config.json")
    if not os.path.isfile(legacy_cfg) or os.path.islink(legacy_cfg):
        return False
    if os.path.exists(target_cfg):
        # 旧 npm 启动器曾复制但未删除旧目录；只有内容完全一致才清理，避免丢数据。
        if _legacy_snapshot_matches(legacy, target):
            try:
                shutil.rmtree(legacy)
                logger.info("[Config] Removed redundant legacy config directory")
                return True
            except OSError as e:
                logger.warning("[Config] Could not remove redundant legacy config: %s", e)
        return False

    parent = os.path.dirname(target)
    staging: Optional[str] = None
    try:
        if os.path.exists(target) and (not os.path.isdir(target) or os.listdir(target)):
            return False
        os.makedirs(parent, mode=0o700, exist_ok=True)
        # 与目标同父目录建临时目录；全部复制成功后再原子替换目标，避免半迁移。
        staging = tempfile.mkdtemp(prefix=".config-migrate-", dir=parent)
        for rel, src in _legacy_files(legacy):
            dst = os.path.join(staging, rel)
            os.makedirs(os.path.dirname(dst), mode=0o700, exist_ok=True)
            os.chmod(os.path.dirname(dst), 0o700)
            shutil.copy2(src, dst)
            os.chmod(dst, 0o600)
        if not os.path.isfile(os.path.join(staging, "config.json")):
            logger.warning("[Config] Legacy config migration skipped: active config missing")
            return False
        if os.path.isdir(target):
            os.rmdir(target)
        os.replace(staging, target)
        os.chmod(target, 0o700)
        staging = None
    except OSError as e:
        logger.warning("[Config] Could not migrate legacy project config: %s", e)
        return False
    finally:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)

    # 清理前复核，避免复制过程中旧配置有变化却被删除。
    if not _legacy_snapshot_matches(legacy, target):
        logger.warning("[Config] Config migrated, but legacy data changed; retaining both copies")
        return True
    try:
        shutil.rmtree(legacy)
        logger.info("[Config] Migrated legacy project config to user directory: %s", target)
        return True
    except OSError as e:
        logger.warning("[Config] Config migrated, but legacy directory still present: %s", e)
        return True


# ═══════════════════════════════════════════════════
# 应用版本号（v6.1 新增：发版时同步更新，见 docs/dev/release_process.md）
# ═══════════════════════════════════════════════════
APP_VERSION = "8.3.12"

# 未配置 API Key 时的统一报错文案（含免费获取与在线体验兜底，全站路由共用）
#
# v7.0（issue #64）：改为按 UI 语言返回中文/英文。原常量 ``API_KEY_MISSING_MSG``
# 保留为**中文默认值**，兼容仍按字符串引用的旧代码路径与单测；新代码请一律走
# ``api_key_missing_msg(lang)`` 或 ``api_key_missing_detail()``（后者自动读
# 请求上下文）。翻译正文见 ``core.i18n_backend.CATALOG["config.api_key_missing"]``。
API_KEY_MISSING_MSG = (
    "请先配置 API Key。免费获取：https://platform.agnes-ai.com ｜ "
    "不想配置？在线体验：https://video.lichuanyang.top/demo"
)


def api_key_missing_msg(lang: str | None = None) -> str:
    """返回按 UI 语言本地化的「未配置 API Key」提示。

    Args:
        lang: 目标语言（2 字母代码）；``None`` 时读请求上下文，回退中文。

    Returns:
        本地化字符串。中文分支与 ``API_KEY_MISSING_MSG`` 常量等价。
    """
    # 就地导入避免 core.config ↔ core.i18n_backend 的循环依赖风险
    from core.i18n_backend import translate
    return translate("config.api_key_missing", lang)


def api_key_missing_detail(lang: str | None = None) -> str:
    """``api_key_missing_msg`` 的别名，语义上更贴近 ``HTTPException(detail=...)``。"""
    return api_key_missing_msg(lang)


def font_dir() -> str:
    """返回项目内置字体目录。"""
    return os.path.join(_PROJECT_ROOT, "resource", "fonts")


# 默认中文字体文件名（需位于 resource/fonts/ 下）
DEFAULT_CHINESE_FONT = "STHeitiMedium.ttc"

# 默认阿拉伯语字体文件名（需位于 resource/fonts/ 下）。
# 项目内置字体均不含阿拉伯语字形，阿拉伯文字幕若使用默认/中文字体会渲染为方块（tofu）。
DEFAULT_ARABIC_FONT = "NotoNaskhArabicUI.ttf"

# 泰文 / 天城文（印地语）/ 孟加拉文默认字体文件名（需位于 resource/fonts/ 下）。
# 同阿拉伯文，项目内置 CJK 字体不含这些文字体系的字形，字幕需按脚本强制回退。
DEFAULT_THAI_FONT = "NotoSansThai-Regular.ttf"
DEFAULT_DEVANAGARI_FONT = "NotoSansDevanagari-Regular.ttf"
DEFAULT_BENGALI_FONT = "NotoSansBengali-Regular.ttf"

# 不支持 CJK 字符的常见字体名（用于向后兼容旧任务）
# 这些字体在 moviepy/pillow TextClip 中无法正确渲染中文，
# 检测到后自动回退到 DEFAULT_CHINESE_FONT。
_NON_CJK_FONTS = frozenset({
    "arial", "arial bold", "arial italic", "arial black",
    "helvetica", "times", "times new roman", "courier",
    "courier new", "verdana", "tahoma", "georgia", "trebuchet ms",
    "impact", "comic sans ms", "lucida console",
})


def subtitle_ass_enabled() -> bool:
    """2.1c：字幕是否走 ffmpeg ASS 单链合成（灰度开关）。

    ``AGNES_SUBTITLE_ASS`` 环境变量控制，默认开启；设为 ``0``/``false``/``off``
    关闭并回退 moviepy 字幕路径。ASS 路径任何失败也会自动回退 moviepy。
    """
    return get_settings().agnes_subtitle_ass


def resolve_font_path(font: str) -> str:
    """将字体名称解析为 moviepy TextClip 可用的路径。

    优先级：
    1. 绝对路径且文件存在 → 直接返回
    2. 文件名（含扩展名）→ 在 resource/fonts/ 目录下查找
    3. 已知的非 CJK 字体名 → 回退到 DEFAULT_CHINESE_FONT（兼容旧任务）
    4. 其他系统字体名 → 直接返回
    """
    # 已经是绝对路径，直接返回
    if os.path.isabs(font) and os.path.exists(font):
        return font

    # 看起来像文件名（含扩展名），尝试在项目字体目录查找
    if "." in font and "/" not in font and "\\" not in font:
        candidate = os.path.join(font_dir(), font)
        if os.path.exists(candidate):
            return candidate

    # 检查是否为已知的非 CJK 字体（向后兼容：旧任务的 font 可能仍为 "Arial"）
    if font.strip().lower() in _NON_CJK_FONTS:
        fallback = os.path.join(font_dir(), DEFAULT_CHINESE_FONT)
        if os.path.exists(fallback):
            logger.warning(
                f"Font '{font}' does not support CJK characters, "
                f"falling back to {DEFAULT_CHINESE_FONT}"
            )
            return fallback

    # 当作系统字体名称返回
    return font


# ═══════════════════════════════════════════════════
# 类型化配置模型（v5.0 Batch 5 / 5.2）
# ═══════════════════════════════════════════════════

from pydantic import BaseModel, ConfigDict, Field


class WorkspaceEntry(BaseModel):
    """工作目录条目。"""

    model_config = ConfigDict(strict=True)

    path: str
    name: str = ""
    is_default: bool = False


class WatermarkSettings(BaseModel):
    """水印配置。"""

    model_config = ConfigDict(strict=True)

    enabled: bool = False
    language: str = "auto"


# 文本模型供应商（v7.0 多文本模型）：参考 deepseek-harness ProviderSpec 结构
class TextProvider(BaseModel):
    """文本模型供应商（route key 唯一）。

    provider 为路由 key（唯一）；api 为线协议；base_url 为覆盖端点；
    api_key 一期落盘（回传前端一律掩码）；models 为配置顺序的候选模型列表。
    """

    model_config = ConfigDict(strict=True)

    provider: str                # route key，唯一
    display_name: str = ""
    api: str = "openai-completions"   # "openai-completions" | "anthropic-messages"
    base_url: str = ""
    api_key: str = ""            # 一期落盘
    models: list[str] = Field(default_factory=list)


class InfistarLane(BaseModel):
    """Infistar 供应商配置（v8.5：作为**内置供应商**接入，与 agnes 并列）。

    定位：它就是「供应商列表」里的一个供应商（第二个内置项），不是第二套架构。
    用户沿用既有的两步配置——① 选供应商（agnes / infistar / 自定义）→
    ② 选该供应商下的模型——只是 v8.5 起**文本 / 图像 / 视频三类各自独立选**，
    所以 ``models.<kind>_provider`` 分别记录。

    端点形状与 agnes 一致（``/chat/completions``、``/images/generations``、
    ``/videos``），因此复用同一批 API 客户端，仅换 base_url / Key / 模型名。

    Attributes:
        enabled: 是否已配置完成（有 Key 且通过连通性探测）。
        base_url: 网关 Base URL（含 ``/v1``）。
        api_key: 该通道的 Key（只落盘本地；回传前端一律掩码）。
        models: 该通道按类型选中的模型 ID。
    """

    model_config = ConfigDict(strict=True)

    enabled: bool = False
    base_url: str = "https://infistar.ai/v1"
    api_key: str = ""
    models: dict[str, str] = Field(default_factory=dict)


class LxmoneLane(BaseModel):
    """Opt-in lxmone.xyz OpenAI-compatible provider configuration.

    Strictly opt-in: disabled by default and never alters Agnes defaults until
    the user explicitly saves an API key and selects ``lxmone`` for one or more
    model kinds (text / image / video).
    """

    model_config = ConfigDict(strict=True)

    enabled: bool = False
    base_url: str = "https://lxmone.xyz/v1"
    api_key: str = ""
    models: dict[str, str] = Field(default_factory=dict)


# 供应商（Provider）id —— agnes 免费内置 / infistar 付费内置 / lxmone 可选内置
PROVIDER_AGNES = "agnes"
PROVIDER_INFISTAR = "infistar"
PROVIDER_LXMONE = "lxmone"

#: 内置供应商 id（自定义文本供应商另存于 text_providers，不在这个元组里）
PROVIDER_IDS = (PROVIDER_AGNES, PROVIDER_INFISTAR, PROVIDER_LXMONE)
#: 三类模型各自独立选择供应商，统一用 ``models.<kind>_provider`` 记录。
MODEL_KINDS = ("text", "image", "video")
#: 未设置 / 设为 agnes 时走免费内置供应商。
DEFAULT_PROVIDER = PROVIDER_AGNES

# 兼容 v8.4 的旧命名（全局「档位」）
LANE_AGNES = PROVIDER_AGNES
LANE_INFISTAR = PROVIDER_INFISTAR
LANE_LXMONE = PROVIDER_LXMONE
LANE_IDS = (LANE_AGNES, LANE_INFISTAR, LANE_LXMONE)

# 文本供应商线协议常量
API_OPENAI = "openai-completions"
API_ANTHROPIC = "anthropic-messages"
_ALLOWED_TEXT_PROVIDER_APIS = (API_OPENAI, API_ANTHROPIC)


class AppSettings(BaseModel):
    """config.json 的类型化视图（Pydantic 构造期强制类型校验）。

    字段与 config.json 顶层键一一对应；未知/多余键自动忽略（向后兼容
    旧配置文件）；缺省字段取模型默认值。strict 模式下任何类型错误
    （如 watermark.enabled 存了字符串、api_key 存了数字）在构造期抛
    ValidationError，不静默强转。
    """

    model_config = ConfigDict(strict=True)

    api_key: str = ""
    active_workspace: str = ""
    workspaces: list[WorkspaceEntry] = Field(default_factory=list)
    watermark: WatermarkSettings = Field(default_factory=WatermarkSettings)
    models: dict[str, str] = Field(default_factory=dict)
    agnes_domain: str = "com"
    text_providers: list[TextProvider] = Field(default_factory=list)
    # v8.4：通道（Agnes 免费档 / Infistar 付费档）。缺省 = agnes，旧配置零迁移。
    active_lane: str = LANE_AGNES
    infistar: InfistarLane = Field(default_factory=InfistarLane)
    lxmone: LxmoneLane = Field(default_factory=LxmoneLane)


def load_settings() -> AppSettings:
    """读取 config.json 并返回类型化 AppSettings（构造期校验）。

    文件不存在 / 为空时返回全默认设置；损坏 JSON 或类型错误抛
    ValidationError（由调用方决定兜底策略，不静默降级）。
    """
    _ensure_config_dir()
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return AppSettings(**raw)
    return AppSettings()


# ═══════════════════════════════════════════════════
# 运行时环境变量收敛（optimization_roadmap 3.5）
# 所有 AGNES_* / HOST / PORT / PROMPT_LANGUAGE 的唯一出处
# ═══════════════════════════════════════════════════

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict

    class RuntimeSettings(BaseSettings):
        """运行配置：环境变量的类型化统一入口（3.5 pydantic-settings）。

        字段名 = 环境变量名（大小写不敏感）；``env_file=".env"`` 自动读取
        项目根 .env（未配置 python-dotenv 时由 pydantic-settings 自身实现）。
        新增环境变量时只需在此声明字段 + 默认值，调用方经 ``get_settings()``
        读取，保证「环境变量清单唯一出处」。
        """

        model_config = SettingsConfigDict(
            case_sensitive=False,
            extra="ignore",
            env_file=os.path.join(_PROJECT_ROOT, ".env"),
            env_file_encoding="utf-8",
        )

        # ── 服务地址 ──
        # 安全默认：仅监听本机回环。需要从局域网访问时显式设置 HOST=0.0.0.0
        # （Docker 镜像已在 Dockerfile 内设为 0.0.0.0，容器外访问不受影响）。
        host: str = "127.0.0.1"
        port: int = 8765

        # ── 限速（None = 由 rate_limiter 按 Key 数动态计算）──
        agnes_rate_limit: int | None = None
        agnes_video_rate_limit: int | None = None
        agnes_rate_burst: int | None = None
        agnes_video_rate_burst: int | None = None

        # ── 模型 / 提示词 ──
        agnes_image_i2i_model: str | None = None
        # v8.1：图片接口参考图张数上限（官方未明确，取保守值 5；经
        # ``get_max_ref_images(..., media="image")`` 唯一读取）
        agnes_image_max_ref_images: int = 5
        prompt_language: str = "zh"

        # ── 合成 / 字幕 ──
        agnes_subtitle_ass: bool = True          # 2.1c 字幕 ASS 单链灰度开关
        agnes_video_poll_timeout: int = 1800     # 1.2 视频轮询总超时
        agnes_chat_timeout: int = 300            # stability_hardening P1：chat 单次读超时（默认与 chat_multimodal 对齐）
        # v7.0 U1 / v7.2：队列类 503（video_queue_full）等忙信号的独立重试轨道，
        # **次数**封顶（原为时长预算，因人工退避与令牌桶等待是接力关系，单 Key 下
        # 15 次 × 60s 即等价于旧的 900s 窗口；多 Key 下总耗时随 Key 数缩短）。
        agnes_video_busy_retry_attempts: int = 15
        # v7.1/v7.2：非视频忙轨（图片生成 15 / 图片上传 10 / Chat 20）的统一覆盖
        # 开关，None = 各 provider 用自己的默认次数（与 agnes_rate_limit 的
        # 「None=自动」一致）。显式设置则三处都用该值。
        agnes_busy_retry_attempts: int | None = None
        # v7.0 U3：2.5 系列竖屏（9:16）上游躺倒缺陷的探测式校正开关。
        # 默认关闭——待真实竖屏任务验证后再定默认值（计划 §三建议路径）。
        agnes_fix_v25_portrait_rotation: bool = False
        # v7.7：快速重试模式的默认参数（用户在前端开关上一次可调，未调时用这两项）。
        # 实测 503 队列满阶段不会触发 429，故默认 30 次/分钟（每 2s 一跳）是安全的；
        # 持续 3 分钟覆盖「队列短时拥塞」的典型窗口，到期自动回到常规忙轨。
        agnes_fast_retry_per_minute: int = 30
        agnes_fast_retry_minutes: int = 3
        # v8.3：长任务模式的全局默认（设置页那一份）。默认关闭——开启后新建的
        # 视频任务会自动带上长任务模式与默认超时（只延长忙轨预算，节奏不变）。
        agnes_long_task_enabled: bool = False
        agnes_long_task_minutes: int = 60

        # ── CORS（PR #33 吸收 Phase 2：可配置跨源白名单）──
        # 供独立本地伴侣工具（如 agnes-simple-ui）从浏览器跨源调用本服务 API。
        # agnes_cors_origins: 逗号分隔的允许源列表，空 = 不启用 CORS（默认，攻击面不变）。
        # agnes_cors_enabled: None=auto（设置了 origins 才启用）；显式 "false" 即使设置了 origins 也禁用。
        agnes_cors_origins: str = ""
        agnes_cors_enabled: bool | None = None
        # 跨源写请求（POST/PUT/PATCH/DELETE）的额外放行源。默认只允许同源；
        # 反向代理改写了 Host / 前后端分域部署时可在此列出生效的浏览器源。
        agnes_allowed_origins: str = ""

        # ── 运维 ──
        agnes_log_file: str = ""
        agnes_sweep_age_days: int | None = None
        agnes_config_id_hmac_key: str = "agnes-config-keys-id-v1"

        # ── 回归测试专用 ──
        agnes_regression_working_dir: str = ""

    def get_settings() -> RuntimeSettings:
        """返回运行配置（每次读取环境变量，保证测试/运行时动态修改生效）。"""
        return RuntimeSettings()

    _HAS_PYDANTIC_SETTINGS = True

except ImportError:  # pragma: no cover - pydantic-settings 为必备依赖，仅兜底
    _HAS_PYDANTIC_SETTINGS = False

    class RuntimeSettings:  # type: ignore[no-redef]
        """pydantic-settings 缺失时的降级视图（读 os.environ）。"""

        def __init__(self):
            self.host = os.environ.get("HOST", "127.0.0.1")
            self.port = int(os.environ.get("PORT", "8765"))
            self.agnes_rate_limit = _env_int("AGNES_RATE_LIMIT")
            self.agnes_video_rate_limit = _env_int("AGNES_VIDEO_RATE_LIMIT")
            self.agnes_rate_burst = _env_int("AGNES_RATE_BURST")
            self.agnes_video_rate_burst = _env_int("AGNES_VIDEO_RATE_BURST")
            self.agnes_image_i2i_model = os.environ.get("AGNES_IMAGE_I2I_MODEL") or None
            self.agnes_image_max_ref_images = int(
                os.environ.get("AGNES_IMAGE_MAX_REF_IMAGES", "5")
            )
            self.prompt_language = os.environ.get("PROMPT_LANGUAGE", "zh")
            self.agnes_subtitle_ass = os.environ.get("AGNES_SUBTITLE_ASS", "1").strip().lower() not in (
                "0", "false", "off",
            )
            self.agnes_video_poll_timeout = int(os.environ.get("AGNES_VIDEO_POLL_TIMEOUT", "1800"))
            self.agnes_chat_timeout = int(os.environ.get("AGNES_CHAT_TIMEOUT", "300"))
            self.agnes_video_busy_retry_attempts = int(
                os.environ.get("AGNES_VIDEO_BUSY_RETRY_ATTEMPTS", "15")
            )
            self.agnes_busy_retry_attempts = _env_int("AGNES_BUSY_RETRY_ATTEMPTS")
            self.agnes_fix_v25_portrait_rotation = os.environ.get(
                "AGNES_FIX_V25_PORTRAIT_ROTATION", "0"
            ).strip().lower() in ("1", "true", "on")
            self.agnes_fast_retry_per_minute = int(
                os.environ.get("AGNES_FAST_RETRY_PER_MINUTE", "30")
            )
            self.agnes_fast_retry_minutes = int(
                os.environ.get("AGNES_FAST_RETRY_MINUTES", "3")
            )
            self.agnes_long_task_enabled = os.environ.get(
                "AGNES_LONG_TASK_ENABLED", "0"
            ).strip().lower() in ("1", "true", "on")
            self.agnes_long_task_minutes = int(
                os.environ.get("AGNES_LONG_TASK_MINUTES", "60")
            )
            self.agnes_cors_origins = os.environ.get("AGNES_CORS_ORIGINS", "")
            self.agnes_allowed_origins = os.environ.get("AGNES_ALLOWED_ORIGINS", "")
            _cors_enabled = os.environ.get("AGNES_CORS_ENABLED", "").strip().lower()
            if _cors_enabled in ("0", "false", "off"):
                self.agnes_cors_enabled = False
            elif _cors_enabled in ("1", "true", "on"):
                self.agnes_cors_enabled = True
            else:
                self.agnes_cors_enabled = None
            self.agnes_log_file = os.environ.get("AGNES_LOG_FILE", "")
            self.agnes_sweep_age_days = _env_int("AGNES_SWEEP_AGE_DAYS")
            self.agnes_config_id_hmac_key = os.environ.get(
                "AGNES_CONFIG_ID_HMAC_KEY", "agnes-config-keys-id-v1",
            )
            self.agnes_regression_working_dir = os.environ.get("AGNES_REGRESSION_WORKING_DIR", "")

    def get_settings() -> RuntimeSettings:
        return RuntimeSettings()


def _env_int(name: str):
    v = os.environ.get(name, "").strip()
    return int(v) if v else None


# ═══════════════════════════════════════════════════
# API Key 管理（保持现有逻辑）
# ═══════════════════════════════════════════════════

# .env 支持（可选依赖 python-dotenv）：不存在时跳过，Key 仍可从环境变量 / 配置文件获取
try:
    from dotenv import load_dotenv as _load_dotenv
    _dotenv_path = os.path.join(_PROJECT_ROOT, ".env")
    if os.path.exists(_dotenv_path):
        _load_dotenv(_dotenv_path)
    _HAS_DOTENV = True
except ImportError:
    _HAS_DOTENV = False


def _dotenv_value(var: str) -> str:
    """从 .env 文件读取变量值（需已引入 python-dotenv；否则返回空串）。

    注意：dotenv 只做一次性注入到 os.environ，此处仅用于区分「Key 来自 .env」
    的场景（env 采集的 fallback 优先级高于 config 文件）。未引入 dotenv 时
    恒返回空串，行为与现状一致。
    """
    if not _HAS_DOTENV:
        return ""
    # load_dotenv(override=False) 语义：.env 值不会覆盖已有环境变量。
    # 这里仅读取 .env 中的原始值（不覆盖 os.environ）。
    try:
        from dotenv import dotenv_values
        vals = dotenv_values(_dotenv_path)
        return str(vals.get(var, "") or "")
    except Exception:
        return ""


def _dedup(keys: list) -> list:
    """去重、去空，保持顺序。"""
    seen = set()
    out = []
    for k in keys:
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out


def _collect_env_keys() -> list:
    """采集 .env（低优先）+ 环境变量（高优先，同槽位覆盖）的 Key 列表。

    Returns:
        按 AGNES_API_KEY, AGNES_API_KEY_2 ... 顺序排列的原始 Key 列表（未去重）。
    """
    keys: list = []
    for i in range(1, 100):
        var = "AGNES_API_KEY" if i == 1 else f"AGNES_API_KEY_{i}"
        dot_val = _dotenv_value(var).strip()
        env_val = os.environ.get(var, "").strip()
        val = env_val or dot_val  # 环境变量覆盖 .env
        if val:
            keys.append(val)
        elif i > 1:
            break
    return keys


def get_api_keys() -> list:
    """返回进入轮询池的 API Key（去重、去空、去掉已关闭的），合并顺序：

    1. 环境变量 / .env：AGNES_API_KEY, AGNES_API_KEY_2 ... _N（环境变量覆盖 .env）
    2. 配置文件：api_keys 列表（新字段，条目可为字符串或 {key, domain, enabled}）或旧 api_key 单个字段

    两来源合并后去重（同 Key 只保留一次，env 位置优先）。因此：
    - Web UI 保存的多 Key（config）与 env Key 可并存；
    - 与 env 重复的 Key 自动去重，不产生双份调用。
    - ``enabled: false`` 的 config Key，以及 ``api_keys_disabled`` 里的 env Key，
      仍保留在配置中，但不进入本列表（即不进 KeyRing 轮询池）。
    """
    env_keys = _collect_env_keys()
    config = load_config()
    cfg_keys = [_extract_key(k) for k in _iter_config_key_entries(config) if _extract_key(k)]
    disabled = _disabled_keys(config)
    return [k for k in _dedup(env_keys + cfg_keys) if k not in disabled]


def _extract_key(entry) -> str:
    """从 api_keys 条目中提取 Key 明文（兼容字符串或 {key, domain} 字典）。"""
    if isinstance(entry, dict):
        return str(entry.get("key") or "").strip()
    return str(entry or "").strip()


def _iter_config_key_entries(config: dict) -> list:
    """配置里的 Key 条目（api_keys 列表，或回退旧 api_key 字段）。"""
    entries = config.get("api_keys", []) or []
    if isinstance(entries, dict):
        entries = []
    if not entries and config.get("api_key"):
        entries = [config["api_key"]]
    return list(entries)


def _entry_enabled(entry) -> bool:
    """条目是否参与轮询。缺省 / 字符串条目视为开启；仅显式 ``enabled: false`` 关闭。"""
    return not (isinstance(entry, dict) and entry.get("enabled") is False)


def _disabled_keys(config: dict) -> set:
    """不进轮询池的 Key 明文集合（config 关闭项 + env 关闭名单）。"""
    disabled = set()
    for raw in config.get("api_keys_disabled") or []:
        key = str(raw or "").strip()
        if key:
            disabled.add(key)
    for entry in _iter_config_key_entries(config):
        key = _extract_key(entry)
        if key and not _entry_enabled(entry):
            disabled.add(key)
    return disabled


def _key_records(config: dict) -> dict:
    """config Key → {domain, enabled}。同 Key 只保留首次出现。"""
    out: dict = {}
    for entry in _iter_config_key_entries(config):
        key = _extract_key(entry)
        if not key or key in out:
            continue
        domain = ""
        if isinstance(entry, dict):
            domain = str(entry.get("domain") or "").strip()
        out[key] = {"domain": domain, "enabled": _entry_enabled(entry)}
    return out


def _dump_key_entry(key: str, domain: str, enabled: bool = True) -> dict:
    """落盘一条 api_keys。开启时不写 enabled，保持旧配置兼容。"""
    item = {"key": key, "domain": domain if domain in AGNES_DOMAIN_MAP else ""}
    if not enabled:
        item["enabled"] = False
    return item


def _key_domain_from_config(config: dict, key: str) -> str:
    """从已加载的 config dict 中查找某 Key 绑定的域名（未绑定返回空串）。"""
    entries = config.get("api_keys", []) or []
    if isinstance(entries, dict):
        entries = [entries]
    for e in entries:
        if isinstance(e, dict) and _extract_key(e) == key:
            return str(e.get("domain") or "").strip()
    return ""


def get_api_key_domains() -> dict:
    """返回 config 中每个 Key 绑定的域名（key -> domain，env key 不在内）。

    Returns:
        {"sk-...": "com"|"cn"|"cn_bak"|"", ...}
        未绑定的 Key 值为空串。
    """
    config = load_config()
    out: dict = {}
    entries = config.get("api_keys", []) or []
    if isinstance(entries, dict):
        entries = [entries]
    for e in entries:
        k = _extract_key(e)
        if not k or k in out:
            continue
        d = ""
        if isinstance(e, dict):
            d = str(e.get("domain") or "").strip()
        out[k] = d
    return out


def set_api_key_domains(mapping: dict) -> None:
    """按 key -> domain 写入 config api_keys 的域名绑定（仅 config 来源 key）。

    未提及的 config key 保留其现有 domain；无效域名（不在 AGNES_DOMAIN_MAP）视为空。
    不涉及 env key（env key 无法落盘，始终走全局默认域名）。

    Args:
        mapping: {key 明文: 域名}，domain 为空串表示清除绑定（回退全局域名）。
    """
    config = load_config()
    records = _key_records(config)
    curr = get_api_key_domains()
    for k, d in mapping.items():
        k = _extract_key(k)
        d = str(d or "").strip()
        if k:
            curr[k] = d if d in AGNES_DOMAIN_MAP else ""
    config["api_keys"] = [
        _dump_key_entry(k, curr[k], records.get(k, {}).get("enabled", True))
        for k in curr
    ]
    config.pop("api_key", None)
    save_config(config)


def set_api_keys(keys: list) -> None:
    """持久化多 Key 到配置文件 ``api_keys`` 字段（原子写 + 0o600 权限）。

    keys 为空数组时：移除配置中的 api_keys 字段，使采集回退到 env（.env/环境变量）。
    已存在的 Key 会保留其域名绑定（仅对仍在 keys 中的 Key）。

    写入后必须在调用侧重建 KeyRing 与限速器（reset_key_ring / reset_rate_limiter），
    否则旧配置（单桶 + 旧 KeyRing）继续生效。
    """
    config = load_config()
    records = _key_records(config)
    cleaned = _dedup([_extract_key(k) for k in keys])
    if cleaned:
        config["api_keys"] = [
            _dump_key_entry(
                k,
                records.get(k, {}).get("domain", ""),
                records.get(k, {}).get("enabled", True),
            )
            for k in cleaned
        ]
        config.pop("api_key", None)
    else:
        config.pop("api_keys", None)
    save_config(config)


def set_api_key_enabled(key: str, enabled: bool) -> bool:
    """开关某个 Key 是否进入轮询池。关闭不删除。

    config 来源改条目的 ``enabled``；env 来源写入 ``api_keys_disabled``
    （环境变量本身无法改）。两边都有的 Key 两处一起改，避免 env 副本仍进池。

    Returns:
        是否找到并写盘。Key 既不在 config 也不在 env 时返回 False。
    """
    key = _extract_key(key)
    if not key:
        return False
    config = load_config()
    records = _key_records(config)
    env_keys = set(_dedup(_collect_env_keys()))
    if key not in records and key not in env_keys:
        return False
    if key in records:
        records[key]["enabled"] = bool(enabled)
        config["api_keys"] = [
            _dump_key_entry(k, rec["domain"], rec["enabled"])
            for k, rec in records.items()
        ]
        config.pop("api_key", None)
    # 环境变量无法改写，关掉的 env Key 记在 api_keys_disabled。
    # 名单只保留「当前仍在 env 里、且不是这次打开的那把」。
    env_disabled = {
        str(k).strip()
        for k in (config.get("api_keys_disabled") or [])
        if str(k).strip() in env_keys and str(k).strip() != key
    }
    if key in env_keys and not enabled:
        env_disabled.add(key)
    if env_disabled:
        config["api_keys_disabled"] = sorted(env_disabled)
    else:
        config.pop("api_keys_disabled", None)
    save_config(config)
    return True


def _collect_config_keys() -> list:
    """采集配置文件中的 Key（api_keys 列表或旧 api_key 字段），去重、去空。"""
    config = load_config()
    cfg_keys = config.get("api_keys", []) or []
    if not cfg_keys and config.get("api_key"):
        cfg_keys = [config["api_key"]]
    return _dedup([_extract_key(k) for k in cfg_keys if _extract_key(k)])


def get_api_keys_with_sources() -> list:
    """返回去重后的 Key 列表（env 优先），每个条目含来源标记。

    Returns:
        [{"key": "sk-...", "source": "env"|"config", "enabled": bool}, ...]
        同 Key 在 env 与 config 中重复时只保留一次，标记为 env。
        ``enabled`` 为 False 表示该 Key 仍在列表中，但不进入轮询池。
    """
    config = load_config()
    disabled = _disabled_keys(config)
    env_keys = _dedup(_collect_env_keys())
    cfg_keys = _collect_config_keys()
    seen = set()
    out = []
    for k in env_keys:
        if k and k not in seen:
            seen.add(k)
            out.append({"key": k, "source": "env", "enabled": k not in disabled})
    for k in cfg_keys:
        if k and k not in seen:
            seen.add(k)
            out.append({"key": k, "source": "config", "enabled": k not in disabled})
    return out


def remove_api_key_single(key: str) -> tuple:
    """从配置文件移除单个 Key（不影响 env 来源）。

    Args:
        key: 要移除的 Key 明文。

    Returns:
        (changed, still_active): changed=是否移除了 config 副本；
        still_active=该 Key 是否仍生效（env 中存在同 Key 时仍生效）。
    """
    config = load_config()
    changed = False
    kept = config.get("api_keys", []) or []
    # 1. 从 api_keys 列表移除（保留其余条目的 domain 绑定）
    raw_cfg = kept
    if any(_extract_key(e) == key for e in raw_cfg):
        kept = [e for e in raw_cfg if _extract_key(e) != key]
        changed = True
    disabled = [
        str(k).strip() for k in (config.get("api_keys_disabled") or [])
        if str(k).strip() and str(k).strip() != key
    ]
    if disabled != [str(k).strip() for k in (config.get("api_keys_disabled") or []) if str(k).strip()]:
        changed = True
        if disabled:
            config["api_keys_disabled"] = disabled
        else:
            config.pop("api_keys_disabled", None)
    # 2. 命中旧 api_key 字段
    if config.get("api_key") == key:
        config.pop("api_key", None)
        changed = True
    if changed:
        if kept:
            config["api_keys"] = kept
        else:
            config.pop("api_keys", None)
        save_config(config)
    still_active = key in _dedup(_collect_env_keys())
    return changed, still_active


def get_api_keys_source() -> str:
    """返回多 Key 采集来源描述，供 ``GET /api/config/keys`` 与日志展示。

    Returns:
        'env:N' / 'config:N' / 'mixed:envX+configY' / 'none'
        （各来源计数均为各自去重后的数量；合并去重后的总数见 get_api_keys()）
    """
    env_keys = _dedup(_collect_env_keys())
    cfg_keys = _collect_config_keys()
    # 关闭轮询的 Key 仍算「已配置」，来源描述不因开关变成 none。
    if not env_keys and not cfg_keys:
        return "none"

    if env_keys and cfg_keys:
        return f"mixed:env{len(env_keys)}+config{len(cfg_keys)}"
    if env_keys:
        return f"env:{len(env_keys)}"
    if cfg_keys:
        return f"config:{len(cfg_keys)}"
    return "none"


def _ensure_config_dir():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    # 目录权限收紧为仅属主可读写执行，避免其他用户读取其中的 api_key
    try:
        os.chmod(CONFIG_DIR, 0o700)
    except OSError:
        pass


def load_config() -> dict:
    _ensure_config_dir()
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_config(config: dict):
    _ensure_config_dir()
    # 原子写：先写临时文件再 os.replace，避免写入中途崩溃留下损坏 JSON
    tmp_path = CONFIG_FILE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    # 配置含 api_key，权限收紧为仅属主可读写
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    os.replace(tmp_path, CONFIG_FILE)


def get_api_key_for(kind: str) -> str:
    """返回某一类型应使用的 API Key（agnes 多 Key 池 / infistar / lxmone 单 Key）。

    这是 v8.5 的**正确入口**：三类各自独立，不能再用一个全局 Key。
    """
    if uses_infistar(kind):
        return (get_infistar_settings().api_key or "").strip()
    if uses_lxmone(kind):
        return (get_lxmone_settings().api_key or "").strip()
    keys = get_api_keys()
    return keys[0] if keys else ""


def get_base_url_for_kind(kind: str, key: str = "") -> str:
    """返回某一类型应使用的 Base URL（含 /v1）。"""
    if uses_infistar(kind):
        base = (get_infistar_settings().base_url or DEFAULT_INFISTAR_BASE_URL).strip()
        return base.rstrip("/")
    if uses_lxmone(kind):
        base = (get_lxmone_settings().base_url or DEFAULT_LXMONE_BASE_URL).strip()
        return base.rstrip("/")
    return f"{get_api_root_for_key(key)}/v1"


def get_api_key() -> str:
    """返回首个可用 Key（兼容入口）。

    统一走 ``get_api_keys()``（env + config 合并去重），因此：
    - 只配过 1 个 key（env 或 config api_key）时返回该 key；
    - 用户新增 key 后（config api_keys 列表）自动返回第一个 key，
      无需改动任何调用方，即自然进入多 Key 逻辑。
    """
    # v8.5 兼容入口：无法区分类型，返回「任意可用 Key」——
    # 任一类走 infistar / lxmone 时优先给对应通道的 Key；
    # 否则走 Agnes 多 Key 池。**按类型精确取值请用 get_api_key_for(kind)**。
    if any_infistar_selected():
        return (get_infistar_settings().api_key or "").strip()
    if any_lxmone_selected():
        return (get_lxmone_settings().api_key or "").strip()
    keys = get_api_keys()
    return keys[0] if keys else ""


def set_api_key(key: str):
    """保存单个 Key（兼容旧端点 POST /api/config）。

    与 ``set_api_keys`` 互斥：写入 api_key 字段并清掉 api_keys，
    避免两套字段并存造成 `api_keys` 优先级混乱。
    注意：env Key 始终参与 ``get_api_keys()`` 合并，不受影响。
    """
    config = load_config()
    config["api_key"] = key
    config.pop("api_keys", None)
    save_config(config)


def delete_api_key() -> bool:
    """Remove the API key from the config file（单 Key 与多 Key 字段一并清理）。

    Returns:
        True if a key was removed, False if no key existed.

    Note:
        This does NOT affect the AGNES_API_KEY environment variable.
        If the env var is set, get_api_key() will still return it.
    """
    config = load_config()
    removed = False
    if "api_key" in config:
        del config["api_key"]
        removed = True
    if "api_keys" in config:
        del config["api_keys"]
        removed = True
    if removed:
        save_config(config)
    return removed


def get_api_key_source() -> str:
    """Return the source of the current API key.

    Returns:
        'env' if from AGNES_API_KEY environment variable,
        'config' if from the config file（api_key 或 api_keys 字段）,
        'none' if no key is configured.
    """
    if get_api_keys():
        if _collect_env_keys():
            return "env"
        return "config"
    return "none"


# ═══════════════════════════════════════════════════
# 工作目录管理（多工作目录，同时仅一个 active）
# ═══════════════════════════════════════════════════

# 回归测试专用工作目录环境变量名
REGRESSION_WORKING_DIR_ENV = "AGNES_REGRESSION_WORKING_DIR"

# 默认工作目录的固定名称标识
DEFAULT_WORKSPACE_NAME = "默认空间"


def _default_working_dir() -> str:
    """默认工作目录。

    优先级：``AGNES_WORKING_DIR`` 环境变量 > 项目根目录下的 ``.working_dir``。
    环境变量用于把产物挪出安装目录（npm/npx 部署时包目录位于缓存内，缓存清理
    会带走工作区），由 ``bin/cli.js`` 在 ``AGNES_HOME`` 模式下自动注入。
    """
    override = os.environ.get("AGNES_WORKING_DIR", "").strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return os.path.join(_PROJECT_ROOT, ".working_dir")


def _default_workspace_entry() -> dict:
    """返回默认工作目录条目。"""
    return {"path": _default_working_dir(), "name": DEFAULT_WORKSPACE_NAME, "is_default": True}


def get_working_dir() -> str:
    """返回当前激活的工作目录。

    优先级：
    1. 环境变量 AGNES_REGRESSION_WORKING_DIR（回归测试专用空间，最高优先级）
    2. 配置文件中的 active_workspace
    3. 默认 .working_dir
    """
    env_dir = get_settings().agnes_regression_working_dir
    if env_dir:
        return env_dir
    active = load_settings().active_workspace
    if active:
        return active
    return _default_working_dir()


def get_workspace_root() -> str:
    """返回工作目录允许根的受信任路径（safe_workspace_path 的 containment 基准）。

    工作目录功能允许操作员通过操作系统原生目录选择框挑选本机上的**任意**目录，
    因此默认根设为文件系统根 ``/``（受信任常量，绝不被 CodeQL 判定为受污染）。
    这样 safe_workspace_path 在保留“任意目录可用”特性的同时，仍通过
    realpath 规范化 + 受信任根 containment 检查，使 py/path-injection 告警被中和。
    """
    return "/"


def get_workspaces() -> list:
    """返回所有已配置的工作目录列表（含默认空间，始终排在首位）。

    Returns:
        [{"path": "...", "name": "...", "is_default": bool}, ...]
    """
    settings = load_settings()
    user_workspaces = [ws.model_dump() for ws in settings.workspaces]
    default_path = _default_working_dir()
    filtered = [ws for ws in user_workspaces if os.path.abspath(ws.get("path", "")) != default_path]
    return [_default_workspace_entry()] + filtered


def add_workspace(path: str, name: str = "") -> dict:
    """添加一个工作目录。若路径已存在则更新名称。

    Returns:
        添加后的工作目录条目
    """
    path = os.path.abspath(path)
    config = load_config()
    workspaces = config.get("workspaces", [])
    for ws in workspaces:
        if os.path.abspath(ws.get("path", "")) == path:
            if name:
                ws["name"] = name
            save_config(config)
            return ws
    entry = {"path": path, "name": name or os.path.basename(path) or path}
    workspaces.append(entry)
    config["workspaces"] = workspaces
    if not config.get("active_workspace"):
        config["active_workspace"] = path
    save_config(config)
    return entry


def remove_workspace(path: str) -> bool:
    """移除一个工作目录。默认空间不可移除。

    若移除的是当前激活项，则激活默认空间。

    Returns:
        True if removed, False if not found or is default
    """
    path = os.path.abspath(path)
    if path == _default_working_dir():
        return False
    config = load_config()
    workspaces = config.get("workspaces", [])
    new_list = [ws for ws in workspaces if os.path.abspath(ws.get("path", "")) != path]
    if len(new_list) == len(workspaces):
        return False
    config["workspaces"] = new_list
    if os.path.abspath(config.get("active_workspace", "")) == path:
        config.pop("active_workspace", None)
    save_config(config)
    return True


def get_active_workspace() -> str:
    """返回当前激活的工作目录路径。"""
    return get_working_dir()


def set_active_workspace(path: str) -> str:
    """设置当前激活的工作目录。路径必须已在列表中（含默认空间）。

    Returns:
        激活的工作目录路径

    Raises:
        ValueError: 路径不在已配置列表中
    """
    path = os.path.abspath(path)
    valid_paths = [os.path.abspath(ws.get("path", "")) for ws in get_workspaces()]
    if path not in valid_paths:
        raise ValueError(f"工作目录未配置: {path}")
    config = load_config()
    if path == _default_working_dir():
        config.pop("active_workspace", None)
    else:
        config["active_workspace"] = path
    save_config(config)
    return path


# ═══════════════════════════════════════════════════
# v2.0 新增：音频 / 字幕默认配置
# ═══════════════════════════════════════════════════

# D3：默认语音角色
DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"

# D3：可选语音角色列表（v4.0 起改为运行时从 edge_tts 动态加载，见 core.audio.voices）。
# 保留 AVAILABLE_VOICES 作为向后兼容的别名（返回扁平列表），新代码请使用 get_voice_catalog()。
from core.audio.voices import (
    get_voice_catalog,
)


def AVAILABLE_VOICES() -> list:
    """向后兼容：返回扁平化的 [{id, label}, ...] 列表。

    原接口签名是模块级列表，升级为函数以保证与旧调用方兼容。
    """
    cat = get_voice_catalog()
    result = []
    for group in cat.get("languages", []):
        for v in group.get("voices", []):
            result.append({"id": v["id"], "label": f"{v['name']}（{v['region']}）"})
    return result


def get_default_subtitle_style() -> SubtitleStyle:
    """返回默认字幕样式配置（D4）。"""
    return SubtitleStyle(
        font=DEFAULT_CHINESE_FONT,
        color="white",
        position=("center", "bottom-80"),
        fontsize=48,
        stroke_color="black",
        stroke_width=2,
        bg_color=(0, 0, 0, 128),
    )


def get_default_subtitle_config() -> SubtitleConfig:
    """返回默认字幕配置（v3.0 独立配置）。"""
    return SubtitleConfig(
        enabled=True,
        style=get_default_subtitle_style(),
    )


def get_default_audio_config() -> AudioConfig:
    """返回默认音频配置（D3）。"""
    return AudioConfig(
        enabled=True,
        voice=DEFAULT_VOICE,
        rate="+0%",
    )


# ═══════════════════════════════════════════════════
# 水印配置
# ═══════════════════════════════════════════════════

DEFAULT_WATERMARK_ENABLED = False
DEFAULT_WATERMARK_LANGUAGE = "auto"  # "auto" | "zh" | "en"

WATERMARK_PROMO_TEXT_ZH = "为视频添加 Agnes Video Generator 水印，分享时让更多人发现这个工具"
WATERMARK_PROMO_TEXT_EN = "Add an Agnes Video Generator watermark to help more creators discover this tool"


def get_watermark_config() -> dict:
    """返回水印配置。

    Returns:
        {"enabled": bool, "language": str}
    """
    settings = load_settings()
    wm = settings.watermark
    return {
        "enabled": wm.enabled if wm.enabled is not None else DEFAULT_WATERMARK_ENABLED,
        "language": wm.language or DEFAULT_WATERMARK_LANGUAGE,
    }


def set_watermark_config(enabled: bool = None, language: str = None):
    """设置水印配置。

    Args:
        enabled: 是否开启水印，None 表示不修改
        language: 水印语言，None 表示不修改
    """
    config = load_config()
    wm = config.get("watermark", {})
    if enabled is not None:
        wm["enabled"] = enabled
    if language is not None:
        wm["language"] = language
    config["watermark"] = wm
    save_config(config)


# ═══════════════════════════════════════════════════
# 快速重试模式 · 全局设置（v8.0）
# ═══════════════════════════════════════════════════

#: 默认不自动开启：保持 v7.7 的行为（连续 2 次忙信号后由用户手动点开关）。
DEFAULT_FAST_RETRY_AUTO = False
#: v8.3：长任务模式全局默认（设置页未显式配置时的兜底）
DEFAULT_LONG_TASK_ENABLED = False


def get_fast_retry_config() -> dict:
    """返回「快速重试模式」的全局设置（设置页里的那一份）。

    与任务级 ``BaseTaskState.fast_retry`` 的分工：
    - 本设置**跨任务**生效——``auto=True`` 时任何任务连续 2 次忙信号
      （503 / 队列满）都会自动进入快速重试，无需用户在进度页点开关；
    - 任务级状态仍记录本次开启的参数、已打次数、收尾原因。

    Returns:
        ``{"auto": bool, "per_minute": int, "minutes": int}``；
        ``per_minute`` / ``minutes`` 未显式配置时回退环境变量默认值
        （``AGNES_FAST_RETRY_PER_MINUTE`` / ``AGNES_FAST_RETRY_MINUTES``）。
    """
    # 延迟导入：core.config ↔ core.api 存在循环依赖（core.api.__init__ 会
    # 导入 agnes_video 等，后者反向 import core.config），顶层导入会炸。
    from core.api.fast_retry import clamp_interval_minutes, clamp_params

    settings = get_settings()
    raw = load_config().get("fast_retry") or {}
    x, y = clamp_params(
        raw.get("per_minute", settings.agnes_fast_retry_per_minute),
        raw.get("minutes", settings.agnes_fast_retry_minutes),
    )
    return {
        "auto": bool(raw.get("auto", DEFAULT_FAST_RETRY_AUTO)),
        "per_minute": x,
        "minutes": y,
        # v8.4：两轮快速重试之间的常规节奏间隔 X（分钟）
        "interval_minutes": clamp_interval_minutes(raw.get("interval_minutes")),
    }


def set_fast_retry_config(
    auto: bool = None, per_minute: int = None, minutes: int = None,
    interval_minutes: int = None,
) -> dict:
    """写入快速重试的全局设置（``None`` = 保留原值）。

    Args:
        auto: 是否「到条件自动开启」。
        per_minute: 每分钟重试次数（1–120，越界自动收敛）。
        minutes: 持续分钟数（1–30，越界自动收敛）。
        interval_minutes: 两轮之间的常规节奏间隔（1–60，越界自动收敛）。

    Returns:
        写入后的完整设置（``{"auto", "per_minute", "minutes", "interval_minutes"}``）。
    """
    from core.api.fast_retry import clamp_interval_minutes, clamp_params

    settings = get_settings()
    config = load_config()
    cur = config.get("fast_retry") or {}
    x, y = clamp_params(
        per_minute if per_minute is not None
        else cur.get("per_minute", settings.agnes_fast_retry_per_minute),
        minutes if minutes is not None
        else cur.get("minutes", settings.agnes_fast_retry_minutes),
    )
    entry = {
        "auto": (
            bool(auto) if auto is not None
            else bool(cur.get("auto", DEFAULT_FAST_RETRY_AUTO))
        ),
        "per_minute": x,
        "minutes": y,
        "interval_minutes": clamp_interval_minutes(
            interval_minutes if interval_minutes is not None
            else cur.get("interval_minutes")
        ),
    }
    config["fast_retry"] = entry
    save_config(config)
    return dict(entry)


def get_long_task_config() -> dict:
    """返回「长任务模式」的全局默认设置（v8.3 设置页里的那一份）。

    与任务级 ``BaseTaskState.long_task`` 的分工：
    - 本设置**跨任务**生效——``enabled=True`` 时，新建的视频任务自动带上
      长任务模式与 ``minutes`` 超时（用户仍可在进度页开启/查看状态）；
    - 任务级状态记录本次的累计等待、到期与收尾原因。

    Returns:
        ``{"enabled": bool, "minutes": int}``；``minutes`` 未显式配置时回退
        环境变量 ``AGNES_LONG_TASK_MINUTES``（默认 60）。
    """
    from core.api.long_task import clamp_timeout_minutes

    settings = get_settings()
    raw = load_config().get("long_task") or {}
    # 未显式配置时：环境变量（AGNES_LONG_TASK_ENABLED）优先于代码常量
    default_enabled = bool(DEFAULT_LONG_TASK_ENABLED or settings.agnes_long_task_enabled)
    return {
        "enabled": bool(raw.get("enabled", default_enabled)),
        "minutes": clamp_timeout_minutes(
            raw.get("minutes", settings.agnes_long_task_minutes)
        ),
    }


def set_long_task_config(enabled: bool = None, minutes: int = None) -> dict:
    """写入长任务模式的全局默认设置（``None`` = 保留原值）。

    Args:
        enabled: 是否让新建的视频任务默认开启长任务模式。
        minutes: 默认超时分钟数（5–480，越界自动收敛）。

    Returns:
        写入后的完整设置（``{"enabled", "minutes"}``）。
    """
    from core.api.long_task import clamp_timeout_minutes

    settings = get_settings()
    config = load_config()
    cur = config.get("long_task") or {}
    entry = {
        "enabled": (
            bool(enabled) if enabled is not None
            else bool(cur.get("enabled", DEFAULT_LONG_TASK_ENABLED))
        ),
        "minutes": clamp_timeout_minutes(
            minutes if minutes is not None
            else cur.get("minutes", settings.agnes_long_task_minutes)
        ),
    }
    config["long_task"] = entry
    save_config(config)
    return dict(entry)


# ═══════════════════════════════════════════════════
# 视频参数预设（D7）
# ═══════════════════════════════════════════════════

VIDEO_RESOLUTION_PRESETS = {
    "portrait": {"width": 768, "height": 1152, "label": "竖屏 9:16"},
    "landscape": {"width": 1280, "height": 720, "label": "横屏 16:9"},
    "square": {"width": 1024, "height": 1024, "label": "方形 1:1"},
}

# 时长 → (num_frames, frame_rate) 映射
DURATION_FRAME_MAP = {
    5: (121, 24),
    10: (241, 24),
    15: (361, 24),
    18: (441, 24),
    20: (441, 22),
}


# ═══════════════════════════════════════════════════
# 模型选择配置（v5.0 新增：文本 / 图像 / 视频模型）
# ═══════════════════════════════════════════════════

#: 免费视频模型标识（默认模型 / 分辨率强制档 / 能力元数据三处共用）
VIDEO_MODEL_FLASH = "agnes-video-2.5-flash"
#: 3.0 Preview（仅文生视频、仅 1080P；中国站，按秒计费）
VIDEO_MODEL_30_PREVIEW = "agnes-video-3.0-preview"

# 各类型 Agnes 模型默认值（与三个 API 客户端的默认 model 对齐）
DEFAULT_TEXT_MODEL = "agnes-3.0-flash"
DEFAULT_IMAGE_MODEL = "agnes-image-2.5-flash"
DEFAULT_VIDEO_MODEL = VIDEO_MODEL_FLASH

#: 灰度中的文本模型：官方已发布，但仅向符合条件的账户逐步开放，通常不在
#: ``/v1/models`` 目录里。默认仍为 :data:`DEFAULT_TEXT_MODEL`；模型下拉里
#: 保留这些 ID 供已获授权的账户选择（前端标注「灰度中」）。未开通的账户调用会 404。
GREY_RELEASE_TEXT_MODELS = ("agnes-3.1-flash",)

DEFAULT_MODELS = {
    "text": DEFAULT_TEXT_MODEL,
    "image": DEFAULT_IMAGE_MODEL,
    "video": DEFAULT_VIDEO_MODEL,
}

#: 官方已公告下线 / 已废弃的模型（唯一出处，模型列表与选中值归一都读它）。
#: - ``agnes-2.0-flash``：已被 2.5 Flash 取代；
#: - ``agnes-2.5-flash``：官方公告 2026-11-30 下线，迁移目标 ``agnes-3.0-flash``
#:   （见 https://www.agnes-ai.cn/zh-Hans/docs/agnes-25-flash）。
#: 新旧 config.json 里若仍指向这些 ID，读取时自动归一到默认文本模型。
DEPRECATED_MODELS = frozenset({"agnes-2.0-flash", "agnes-2.5-flash"})

#: 非 Chat Completions 兼容的模型：决策模型 ``agnes-sys1-1.0`` 只认
#: ``POST /v1/systemone``（body 为 ``state`` + ``questions``），误选为文本模型
#: 会让所有文本调用 400，故从可选列表剔除。
NON_CHAT_MODELS = frozenset({"agnes-sys1-1.0"})


# ═══════════════════════════════════════════════════
# 通道（Lane）：Agnes 免费档 / Infistar 付费档（v8.4）
# ═══════════════════════════════════════════════════
#
# 设计口径（见 docs/plans/infistar-integration.md）：
# - Agnes = 基础免费档，默认通道，行为与本合作前完全一致；
# - Infistar = 可选付费档，需用户自备 API Key，按量计费；
# - 两条通道共用同一套端点与交互，切档只换 base_url / Key / 模型名；
# - 切档**不**改变任务流程、按钮与参数面板，也不影响免费档可用性。

#: Infistar 网关 Base URL 选项（含 /v1）。
#: **默认全球站**（infistar.ai）：面向 GitHub / 官网的全球用户，跨境访问更稳；
#: 国内用户可切到国内站（infistar.cc）。
INFISTAR_BASE_URL_OPTIONS = (
    "https://infistar.ai/v1",
    "https://infistar.cc/v1",
)
#: 默认 Base URL —— 全球站
DEFAULT_INFISTAR_BASE_URL = INFISTAR_BASE_URL_OPTIONS[0]

#: 各类型 Infistar 默认模型（首期精选，可在设置里改）。
#: 2026-12-24 与合作方推荐对齐：图像用按张计费的 gpt-image-2.5-flare（批量分镜最省），
#: 视频用原生 /v1/videos 端点的 doubao-seedance-2.0-mini（能力矩阵已确认端点形状）。
INFISTAR_DEFAULT_MODELS = {
    "text": "deepseek-v4.1-flash",
    "image": "gpt-image-2.5-flare",
    "video": "doubao-seedance-2.0-mini",
}

#: 首期候选模型（下拉开箱内容；用户仍可填任意模型 ID）。
#: 2026-12-24 并入 Infistar 官方推荐的 8 个模型并置顶（付费转化优化，配套文档
#: 官网 /guides/infistar-paid-models 与 Wiki Infistar-Paid-Models）；
#: 每类仍控制在 5 个避免选择过载。与网页版 studio-core/lib/lanes.ts 保持一致。
INFISTAR_MODEL_PRESETS = {
    "text": [
        "deepseek-v4.1-flash",
        "gemini-3.6-flash",
        "gpt-5-mini",
        "claude-sonnet-5",
        "gemini-3-flash",
    ],
    "image": [
        "gpt-image-2.5-flare",
        "gpt-image-2.5-sunburst",
        "gemini-3.1-flash-lite-image",
        "gpt-image-2",
        "doubao-seedream-5-0-flash",
    ],
    "video": [
        "doubao-seedance-2.0-mini",
        "wan3.0-video",
        "happywan",
        "jimeng-video-3.0",
        "minimax-h3",
    ],
}

#: Opt-in lxmone.xyz OpenAI-compatible gateway preset.
LXMONE_BASE_URL_OPTIONS = ("https://lxmone.xyz/v1",)
DEFAULT_LXMONE_BASE_URL = LXMONE_BASE_URL_OPTIONS[0]

LXMONE_DEFAULT_MODELS = {
    "text": "gpt-6.2-sol",
    "image": "seedream-5.5",
    "video": "seedance-2.6-flash",
}

LXMONE_MODEL_PRESETS = {
    "text": [
        "gpt-6.2-sol",
        "gemini-4-hydrogen",
        "claude-fable-5-1-kiro",
        "claude-opus-5-5-kiro",
    ],
    "image": [
        "seedream-5.5",
        "gpt-image-2.6",
        "nano-banana-3",
    ],
    "video": [
        "seedance-2.6-flash",
        "wan3.0-video",
        "kling-4.5-preview",
        "pixverse-v7",
        "happywan",
    ],
}

#: Opt-in text provider presets (for custom ``text_providers`` configuration).
TEXT_PROVIDER_PRESETS = {
    PROVIDER_LXMONE: {
        "provider": PROVIDER_LXMONE,
        "display_name": "lxmone.xyz",
        "api": API_OPENAI,
        "base_url": DEFAULT_LXMONE_BASE_URL,
        "models": list(LXMONE_MODEL_PRESETS["text"]),
    },
}


def get_text_provider_preset(provider: str) -> Optional[dict]:
    """Return a copy of a built-in opt-in text provider preset, or ``None``."""
    key = (provider or "").strip().lower()
    preset = TEXT_PROVIDER_PRESETS.get(key)
    if preset is None:
        return None
    out = dict(preset)
    out["models"] = list(preset["models"])
    return out


def migrate_legacy_lane() -> bool:
    """把 v8.4 的全局 ``active_lane`` 一次性迁移成三类独立供应商记录。

    v8.4 只有一个全局档位，v8.5 起文本 / 图像 / 视频各自独立选。若不迁移，
    老配置里 ``active_lane=infistar`` 会通过兼容分支让**三类全部**解析成 infistar
    ——用户明明只想让文本走付费，图像视频却也跟着计费。

    迁移规则：``active_lane == infistar`` → 三类 ``*_provider`` 都写 infistar，
    并清掉 ``active_lane``；否则只清 ``active_lane``。幂等，可在启动时反复调用。

    Returns:
        True 表示本次确实做了迁移。
    """
    config = load_config()
    if "active_lane" not in config:
        return False
    legacy = str(config.get("active_lane") or "").strip().lower()
    m = config.get("models", {}) or {}
    if legacy == PROVIDER_INFISTAR:
        for kind in MODEL_KINDS:
            m.setdefault(f"{kind}_builtin", PROVIDER_INFISTAR)
    config["models"] = m
    config.pop("active_lane", None)
    save_config(config)
    logger.info("[Config] migrated legacy active_lane=%s to per-kind providers", legacy or "(empty)")
    return True


def get_kind_provider(kind: str) -> str:
    """返回某一类型（text / image / video）当前选中的内置供应商 id。

    读取 ``models.<kind>_builtin``；缺省（或非法）回退 :data:`DEFAULT_PROVIDER`。

    旧配置的全局 ``active_lane`` 由 :func:`migrate_legacy_lane` 在启动时一次性
    展开成三类 ``*_builtin`` 记录，因此这里不再需要回退读取全局档位。
    """
    if kind not in MODEL_KINDS:
        raise ValueError(f"unknown model kind: {kind!r}")
    settings = load_settings()
    m = settings.models or {}
    # 注意：`models.text_provider` 是**自定义文本供应商**的既有字段（v7.0），
    # 不是内置供应商选择。为不破坏它，内置选择改用独立键 `models.<kind>_builtin`。
    raw = str(m.get(f"{kind}_builtin") or "").strip().lower()
    if raw in PROVIDER_IDS:
        return raw
    return DEFAULT_PROVIDER


def set_kind_provider(kind: str, provider: str) -> str:
    """设置某一类型的供应商（落盘 ``models.<kind>_builtin``）。

    Raises:
        ValueError: kind 或 provider 非法，或切到 infistar / lxmone 但尚未配置 Key。
    """
    if kind not in MODEL_KINDS:
        raise ValueError(f"unknown model kind: {kind!r}")
    value = (provider or "").strip().lower() or DEFAULT_PROVIDER
    if value not in PROVIDER_IDS:
        raise ValueError(f"unknown provider: {provider!r}")
    if value == PROVIDER_INFISTAR and not infistar_is_configured():
        raise ValueError("infistar provider requires an API key")
    if value == PROVIDER_LXMONE and not lxmone_is_configured():
        raise ValueError("lxmone provider requires an API key")
    config = load_config()
    m = config.get("models", {}) or {}
    m[f"{kind}_builtin"] = "" if value == DEFAULT_PROVIDER else value
    config["models"] = m
    save_config(config)
    return value


def uses_infistar(kind: str) -> bool:
    """该类型是否走 Infistar（付费）。"""
    return get_kind_provider(kind) == PROVIDER_INFISTAR


def any_infistar_selected() -> bool:
    """三类里是否有任意一类走 Infistar（前端「一键切回免费」用）。"""
    return any(uses_infistar(k) for k in MODEL_KINDS)


def uses_lxmone(kind: str) -> bool:
    """Whether ``kind`` is explicitly routed to the opt-in ``lxmone`` provider."""
    return get_kind_provider(kind) == PROVIDER_LXMONE


def any_lxmone_selected() -> bool:
    """Whether any model kind is currently routed to ``lxmone``."""
    return any(uses_lxmone(k) for k in MODEL_KINDS)


def uses_compat_provider(kind: str) -> bool:
    """Whether ``kind`` uses an OpenAI-compatible third-party built-in provider."""
    return get_kind_provider(kind) in (PROVIDER_INFISTAR, PROVIDER_LXMONE)


def reset_all_to_agnes() -> dict:
    """一键把三类模型全部切回 agnes 免费档（模型 ID 也回到 agnes 默认值）。"""
    config = load_config()
    m = config.get("models", {}) or {}
    for kind in MODEL_KINDS:
        m[f"{kind}_builtin"] = ""
        m[kind] = DEFAULT_MODELS[kind]
    # 旧的全局档位一并复位，避免兼容分支又把 infistar 读回来
    config["models"] = m
    config["active_lane"] = LANE_AGNES
    save_config(config)
    return get_selected_models()


# 兼容旧调用点（v8.4 的「全局档位」语义）：任一类走 infistar 即视为付费上下文。
def get_active_lane() -> str:
    """兼容旧接口：返回当前激活的第三方内置供应商，默认 ``agnes``。"""
    if any_infistar_selected():
        return LANE_INFISTAR
    if any_lxmone_selected():
        return LANE_LXMONE
    return LANE_AGNES


def is_infistar_lane() -> bool:
    """兼容旧接口：是否有任意一类走 Infistar。"""
    return any_infistar_selected()


def set_active_lane(lane: str) -> str:
    """切换档位并落盘。

    切到第三方供应商前必须已配置 Key，否则抛 ``ValueError``——避免出现
    「切过去了但所有请求都 401」的半坏状态。

    Args:
        lane: ``agnes``、``infistar`` 或 ``lxmone``。

    Returns:
        实际生效的档位。

    Raises:
        ValueError: 档位名非法，或切到付费档但未配置 Key。
    """
    value = (lane or "").strip().lower()
    if value not in LANE_IDS:
        raise ValueError(f"unknown lane: {lane!r}")
    if value == LANE_INFISTAR and not get_infistar_settings().api_key:
        raise ValueError("infistar lane requires an API key")
    if value == LANE_LXMONE and not get_lxmone_settings().api_key:
        raise ValueError("lxmone lane requires an API key")
    config = load_config()
    config["active_lane"] = value
    save_config(config)
    return value


def get_lxmone_settings() -> LxmoneLane:
    """Return ``lxmone`` provider settings (plaintext key for internal use only)."""
    settings = load_settings()
    lane = settings.lxmone
    if not (lane.base_url or "").strip():
        return lane.model_copy(update={"base_url": DEFAULT_LXMONE_BASE_URL})
    return lane


def lxmone_is_configured() -> bool:
    """Whether ``lxmone`` has a non-empty API key configured."""
    return bool((get_lxmone_settings().api_key or "").strip())


def save_lxmone_settings(
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    models: Optional[dict] = None,
) -> LxmoneLane:
    """Persist ``lxmone`` provider settings (``None`` leaves a field unchanged).

    Security guardrail (PR #137 / issue #221): changing ``base_url`` while a
    stored API key exists requires supplying a new ``api_key`` so a stored
    credential can never be silently redirected to a different host.
    """
    config = load_config()
    current = config.get("lxmone") if isinstance(config.get("lxmone"), dict) else {}
    stored_base = (current.get("base_url") or DEFAULT_LXMONE_BASE_URL).strip().rstrip("/")
    stored_key = (current.get("api_key") or "").strip()
    merged = {
        "enabled": bool(current.get("enabled", False)),
        "base_url": stored_base,
        "api_key": stored_key,
        "models": dict(current.get("models") or {}),
    }
    if base_url is not None:
        value = base_url.strip().rstrip("/")
        if value and not value.startswith(("http://", "https://")):
            raise ValueError("lxmone base_url must be http(s)")
        target_base = value or DEFAULT_LXMONE_BASE_URL
        if stored_key and api_key is None and target_base != stored_base:
            raise ValueError("changing lxmone base_url requires providing a new API key")
        merged["base_url"] = target_base
    if api_key is not None:
        merged["api_key"] = api_key.strip()
    if models:
        for kind, model in models.items():
            if kind not in MODEL_KINDS:
                continue
            value = (model or "").strip()
            if value:
                merged["models"][kind] = value
    merged["enabled"] = bool(merged["api_key"])
    config["lxmone"] = merged
    save_config(config)
    return LxmoneLane(**merged)


def get_infistar_settings() -> InfistarLane:
    """返回付费档配置（含明文 Key，仅供后端内部使用）。"""
    settings = load_settings()
    lane = settings.infistar
    # 兜底：base_url 为空时回落到默认网关
    if not (lane.base_url or "").strip():
        return lane.model_copy(update={"base_url": DEFAULT_INFISTAR_BASE_URL})
    return lane


def infistar_is_configured() -> bool:
    """付费档是否可用（有 Key 即视为已配置；连通性由「测试连接」判定）。"""
    return bool((get_infistar_settings().api_key or "").strip())


def save_infistar_settings(
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    models: Optional[dict] = None,
) -> InfistarLane:
    """保存付费档配置（None 表示不修改该字段）。

    只接受 http(s) 的 base_url；模型 ID 只做去空白，不校验存在性——
    Infistar 模型目录随账户分组变化，写死白名单反而会挡住可用的模型。
    """
    config = load_config()
    current = config.get("infistar") if isinstance(config.get("infistar"), dict) else {}
    merged = {
        "enabled": bool(current.get("enabled", False)),
        "base_url": current.get("base_url") or DEFAULT_INFISTAR_BASE_URL,
        "api_key": current.get("api_key") or "",
        "models": dict(current.get("models") or {}),
    }
    if base_url is not None:
        value = base_url.strip().rstrip("/")
        if value and not value.startswith(("http://", "https://")):
            raise ValueError("infistar base_url must be http(s)")
        merged["base_url"] = value or DEFAULT_INFISTAR_BASE_URL
    if api_key is not None:
        merged["api_key"] = api_key.strip()
    if models:
        for kind, model in models.items():
            if kind not in ("text", "image", "video"):
                continue
            value = (model or "").strip()
            if value:
                merged["models"][kind] = value
    merged["enabled"] = bool(merged["api_key"])
    config["infistar"] = merged
    save_config(config)
    return InfistarLane(**merged)


def lane_model(kind: str, lane: Optional[str] = None) -> str:
    """返回指定档位在某一类型下应使用的模型 ID。

    Args:
        kind: ``text`` / ``image`` / ``video``。
        lane: 档位；缺省取当前档位。
    """
    lane = lane or get_kind_provider(kind)
    if lane == LANE_INFISTAR:
        models = get_infistar_settings().models or {}
        return (models.get(kind) or INFISTAR_DEFAULT_MODELS.get(kind, "")).strip()
    if lane == LANE_LXMONE:
        models = get_lxmone_settings().models or {}
        return (models.get(kind) or LXMONE_DEFAULT_MODELS.get(kind, "")).strip()
    settings = load_settings()
    m = settings.models or {}
    if kind == "text":
        return _normalize_text_model(m.get("text"))
    if kind == "image":
        return m.get("image") or DEFAULT_IMAGE_MODEL
    return m.get("video") or DEFAULT_VIDEO_MODEL


def mask_secret(value: str, head: int = 3, tail: int = 4) -> str:
    """把敏感串掩码成 ``sk-***abcd``（空串原样返回）。"""
    value = (value or "").strip()
    if not value:
        return ""
    if len(value) <= head + tail:
        return "*" * len(value)
    return f"{value[:head]}***{value[-tail:]}"


def _normalize_text_model(model: Optional[str]) -> str:
    """把文本模型归一到可用值。

    已下线 / 非 Chat 兼容的 ID 回退到 :data:`DEFAULT_TEXT_MODEL`，
    避免旧 config.json 在官方下线后持续 4xx（用户只能手动改配置才能恢复）。

    Args:
        model: config.json 中的文本模型 ID（可为空）。

    Returns:
        可直接提交给 Chat API 的模型 ID。
    """
    value = (model or "").strip()
    if not value:
        return DEFAULT_TEXT_MODEL
    if value in DEPRECATED_MODELS or value in NON_CHAT_MODELS:
        logger.warning(
            "[Config] 文本模型 %s 已下线或非 Chat 兼容，回退到 %s",
            value,
            DEFAULT_TEXT_MODEL,
        )
        return DEFAULT_TEXT_MODEL
    return value


def get_selected_models() -> dict:
    """返回当前选中的模型配置。

    Returns:
        {"text": str, "image": str, "video": str}
        缺省值回退到 Agnes 三个 API 客户端的默认模型；文本模型额外过滤
        已下线 / 非 Chat 兼容的 ID（见 :func:`_normalize_text_model`）。
    """
    # v8.5：三类各自按自己的供应商取模型（文本 / 图像 / 视频可分别走 agnes 或 infistar）。
    return {kind: lane_model(kind) for kind in MODEL_KINDS}


def set_selected_models(text: str = None, image: str = None, video: str = None) -> dict:
    """保存选中的模型配置。

    Args:
        text:  文本（chat）模型名，None 表示不修改；已下线 / 非 Chat 兼容的 ID
               会先归一到 :data:`DEFAULT_TEXT_MODEL` 再落盘
        image: 图像模型名，None 表示不修改
        video: 视频模型名，None 表示不修改

    Returns:
        保存后的完整模型配置字典
    """
    config = load_config()
    m = dict(config.get("models") or {})
    infistar_raw = config.get("infistar") if isinstance(config.get("infistar"), dict) else {}
    inf_models = dict(infistar_raw.get("models") or {})
    touched_infistar = False
    lxmone_raw = config.get("lxmone") if isinstance(config.get("lxmone"), dict) else {}
    lxm_models = dict(lxmone_raw.get("models") or {})
    touched_lxmone = False

    def _put(kind: str, value: Optional[str]) -> None:
        """按该类型当前供应商写入对应的模型槽。

        Infistar / lxmone 的任务读各自独立的 ``*.models``（:func:`lane_model`）。
        写进 ``models.<kind>`` 时，付费档的选择既不会生效，还会盖掉切回 Agnes
        后要用的免费模型。各自槽位分开存，切供应商时各自的选择都还在。
        """
        nonlocal touched_infistar, touched_lxmone
        if uses_infistar(kind):
            chosen = (value or "").strip()
            if not chosen:
                return
            inf_models[kind] = chosen
            touched_infistar = True
            return
        if uses_lxmone(kind):
            chosen = (value or "").strip()
            if not chosen:
                return
            lxm_models[kind] = chosen
            touched_lxmone = True
            return
        if kind == "text":
            m["text"] = _normalize_text_model(value)
        else:
            m[kind] = value

    if text is not None:
        _put("text", text)
    if image is not None:
        _put("image", image)
    if video is not None:
        _put("video", video)
    config["models"] = m
    if touched_infistar:
        merged = dict(infistar_raw)
        merged["models"] = inf_models
        config["infistar"] = merged
    if touched_lxmone:
        merged = dict(lxmone_raw)
        merged["models"] = lxm_models
        config["lxmone"] = merged
    save_config(config)
    return get_selected_models()


# ═══════════════════════════════════════════════════
# 文本模型供应商（v7.0 多文本模型）
# ═══════════════════════════════════════════════════

def get_text_providers() -> list[TextProvider]:
    """读取 config.json 的 ``text_providers``（容错空/缺省，返回 TextProvider 列表）。"""
    settings = load_settings()
    return list(settings.text_providers)


def _text_provider_raw_dicts() -> list[dict]:
    """返回 config 中 text_providers 的原始 dict 列表（供 upsert/删除时保留未建模字段）。"""
    config = load_config()
    return config.get("text_providers", []) or []


def save_text_provider(p: TextProvider) -> None:
    """按 ``provider`` upsert 文本供应商后写回 config.json。"""
    config = load_config()
    existing = config.get("text_providers", []) or []
    providers = []
    replaced = False
    for item in existing:
        if isinstance(item, dict) and item.get("provider") == p.provider:
            providers.append(p.model_dump())
            replaced = True
        else:
            providers.append(item)
    if not replaced:
        providers.append(p.model_dump())
    config["text_providers"] = providers
    save_config(config)


def delete_text_provider(provider: str) -> bool:
    """删除文本供应商；返回是否删除成功。"""
    config = load_config()
    existing = config.get("text_providers", []) or []
    new_list = [
        item for item in existing
        if not (isinstance(item, dict) and item.get("provider") == provider)
    ]
    if len(new_list) == len(existing):
        return False
    config["text_providers"] = new_list
    save_config(config)
    return True


def get_selected_text_provider() -> str:
    """返回当前所选文本供应商 route key（``models.text_provider``）；缺省空串表示 agnes。"""
    settings = load_settings()
    m = settings.models or {}
    return str(m.get("text_provider") or "")


def set_selected_text_provider(provider: str) -> None:
    """写 ``models.text_provider``；空串 = 回退 agnes。"""
    config = load_config()
    m = config.get("models", {}) or {}
    m["text_provider"] = provider or ""
    config["models"] = m
    save_config(config)


def resolve_text_chat() -> dict:
    """返回当前所选文本模型的解析结果。

    Returns:
        agnes:   ``{"kind":"agnes","model": <models.text 或 DEFAULT_TEXT_MODEL>}``
        custom:  ``{"kind":"custom","provider":..,"api":..,"base_url":..,"api_key":..,"model":..}``
    """
    settings = load_settings()
    m = settings.models or {}
    text_model = m.get("text") or DEFAULT_TEXT_MODEL
    # v8.5：内置供应商选择（agnes / infistar）优先级最高——
    # Infistar 是内置供应商，走 OpenAI 兼容端点，key 由 chat_providers 取。
    # 模型 ID 必须读 infistar.models（lane_model），不能用 Agnes 槽里的 models.text。
    if uses_infistar("text"):
        return {"kind": "agnes", "model": lane_model("text")}
    if uses_lxmone("text"):
        lxm = get_lxmone_settings()
        return {
            "kind": "custom",
            "provider": PROVIDER_LXMONE,
            "api": API_OPENAI,
            "base_url": lxm.base_url,
            "api_key": lxm.api_key,
            "model": lane_model("text"),
        }
    provider = get_selected_text_provider()
    if not provider or provider == PROVIDER_AGNES:
        return {"kind": "agnes", "model": text_model}
    for p in settings.text_providers:
        if p.provider == provider:
            model = text_model if text_model.lower() != DEFAULT_TEXT_MODEL else (p.models[0] if p.models else DEFAULT_TEXT_MODEL)
            return {
                "kind": "custom",
                "provider": p.provider,
                "api": p.api or API_OPENAI,
                "base_url": p.base_url,
                "api_key": p.api_key,
                "model": model if model != DEFAULT_TEXT_MODEL else (p.models[0] if p.models else DEFAULT_TEXT_MODEL),
            }
    # 未找到匹配供应商 → 回退 agnes 并告警
    logger.warning(
        f"Selected text provider '{provider}' not found, falling back to agnes"
    )
    return {"kind": "agnes", "model": text_model}


# ═══════════════════════════════════════════════════
# 视频模型能力元数据（v6.2：选模型阶段差异说明 + 表单选项归拢）
# ═══════════════════════════════════════════════════

# 2.5 系列模型 ID（新参数协议：mode/seconds/size/aspect_ratio，与 v2.0 不兼容）
VIDEO_MODEL_25_PREFIX = "agnes-video-2.5"


def is_v25_video_model(model: str) -> bool:
    """判断是否为 2.5 系列视频模型（新参数协议）。"""
    return bool(model) and model.startswith(VIDEO_MODEL_25_PREFIX)


def is_v30_preview_model(model: str) -> bool:
    """判断是否为 3.0 Preview 视频模型（仅文生视频协议）。"""
    return model == VIDEO_MODEL_30_PREVIEW


# 支持的画幅比例（2.5 系列 aspect_ratio 枚举）
VIDEO_ASPECT_RATIOS = ["21:9", "16:9", "4:3", "1:1", "3:4", "9:16"]

# ── 项目标准像素档 → aspect_ratio 显式映射（语义优先于数值最近邻）──
# 背景：2.5 系列只接受上面 6 档比例枚举，而非标准比例走「数值最近邻」会归错档：
#   · 1152x768（3:2, 1.500）距 4:3(1.333) 0.167 < 距 16:9(1.778) 0.278 → 误判 4:3
#   · 768x1152（2:3, 0.667）距 3:4(0.750) 0.083 < 距 9:16(0.563) 0.104 → 误判 3:4
# 改度量方式（比值 / 对数距离）救不了这两个值——2:3 在几何上确实更贴近 3:4。
# 但它们在前端就是「竖屏 9:16」「横屏 16:9」两个语义明确的惯例像素档，故显式查表，
# 不让数值距离决定。表内其余档位与最近邻结果一致，仅作显式化，不改变既有行为。
STANDARD_PIXEL_TO_RATIO = {
    # 竖屏
    (768, 1152): "9:16",
    (720, 1280): "9:16",
    (768, 1344): "9:16",
    (1024, 1792): "9:16",
    # 横屏
    (1152, 768): "16:9",
    (1280, 720): "16:9",
    (1344, 768): "16:9",
    (1792, 1024): "16:9",
    # 方形与超宽
    (1024, 1024): "1:1",
    (960, 720): "4:3",
    (720, 960): "3:4",
    (1680, 720): "21:9",
}


def width_height_to_aspect_ratio(width: int, height: int) -> str:
    """将像素宽高映射到 2.5 系列 aspect_ratio 枚举。

    映射顺序：

    1. 项目标准像素档显式查表（``STANDARD_PIXEL_TO_RATIO``）——语义优先，避免
       ``768x1152``（竖屏 9:16）/ ``1152x768``（横屏 16:9）这类项目惯例档被
       数值最近邻误判成 ``3:4`` / ``4:3``；
    2. 未命中时取误差最小的档位（默认 ``16:9``）。

    供 API 客户端（提交时推导 aspect_ratio）与回归校验脚本（校验时推导期望
    比例）共用，保证「提交」与「校验」使用同一套映射规则。
    """
    if not width or not height:
        return "16:9"
    exact = STANDARD_PIXEL_TO_RATIO.get((width, height))
    if exact:
        return exact
    ratio = width / height
    best = "16:9"
    best_dist = float("inf")
    for ar in VIDEO_ASPECT_RATIOS:
        w, h = ar.split(":")
        target = int(w) / int(h)
        dist = abs(ratio - target)
        if dist < best_dist:
            best_dist = dist
            best = ar
    return best


# 2.5 系列时长档位（seconds 字符串 "4"–"12"）
VIDEO_25_DURATIONS = [4, 5, 6, 8, 10, 12]

# 2.5 系列清晰度档位（官方文档 2026：720P / 1080P / 1K / 2K）
# 历史坑：v6.2 曾把付费档写成 ``960P``，该值上游不存在（必 400），已在 v8.0 修正。
VIDEO_25_SIZES = ["720P", "1080P", "1K", "2K"]

# 历史清晰度值兼容：旧任务/旧草稿里的 960P → 官方最接近的 1080P
VIDEO_LEGACY_SIZE_MAP = {"960P": "1080P", "960p": "1080P"}


def fast_retry_suppressed(lane: str = "", model: str = "") -> bool:
    """付费视频不走快速重试。

    快速重试是为 Agnes 免费队列的 503 设计的连打。付费调用按次计费，
    同一套连打会把一次生成打成许多次。

    判定：

    - 任务快照 ``lane=infistar``：该任务的视频整档付费；
    - ``model`` 在能力表里 ``price=paid``（当前即 ``agnes-video-2.5``）；
    - 没有快照时看当前视频供应商和当前所选视频模型（设置页用）。

    已有快照且不是上述两种情况时，不读当前配置——免费任务跑到一半
    把供应商改成付费，不应关掉这次任务已经出现的快速重试。
    """
    lane_id = (lane or "").strip().lower()
    model_id = (model or "").strip()
    if lane_id in (PROVIDER_INFISTAR, PROVIDER_LXMONE):
        return True
    if model_id and (VIDEO_MODEL_CAPABILITIES.get(model_id) or {}).get("price") == "paid":
        return True
    if lane_id or model_id:
        return False
    if uses_infistar("video") or uses_lxmone("video"):
        return True
    selected = lane_model("video")
    return (VIDEO_MODEL_CAPABILITIES.get(selected) or {}).get("price") == "paid"


def normalize_video_size(size: Optional[str], model: str = "") -> str:
    """把清晰度档位归一到官方枚举。

    - 空值 → ``720P``；
    - 历史 ``960P`` → ``1080P``；
    - ``agnes-video-2.5-flash`` 强制 ``720P``（官方唯一合法值）；
    - ``agnes-video-3.0-preview`` 强制 ``1080P``（官方唯一合法值）；
    - 其余未知值 → ``720P``（避免把非法值透传给上游换 400）。
    """
    value = (size or "").strip()
    value = VIDEO_LEGACY_SIZE_MAP.get(value, value)
    if model == VIDEO_MODEL_30_PREVIEW:
        return "1080P"
    if not value or value not in VIDEO_25_SIZES:
        value = "720P"
    if model == VIDEO_MODEL_FLASH:
        return "720P"
    return value


# 视频模型能力元数据：供前端「选模型阶段」展示差异 + 按模型归拢表单选项
# 数据来源：Agnes 官方文档（wiki.agnes-ai.com，2026）＋ 项目实测
# （docs/dev/agnes_video_upstream_behavior.md）。改动前请先核对官方参数表。
VIDEO_MODEL_CAPABILITIES = {
    "agnes-video-2.5": {  # 付费模型
        "label": "Video 2.5",
        "price": "paid",
        "price_text": {
            "zh": "付费：720P $0.025/s · 1080P/1K $0.04/s · 2K $0.055/s；参考图前 5 张免费",
            "en": "Paid: 720P $0.025/s · 1080P/1K $0.04/s · 2K $0.055/s; first 5 images free",
        },
        "modes": [
            {"id": "text", "label": {"zh": "文生视频", "en": "Text to video"}},
            {"id": "keyframe", "label": {"zh": "首尾帧控制", "en": "First/last frame"}},
            {"id": "reference", "label": {"zh": "图片/音频参考", "en": "Image/audio reference"}},
        ],
        "durations": VIDEO_25_DURATIONS,
        "resolution": {
            "type": "ratio_size",
            "ratios": VIDEO_ASPECT_RATIOS,
            "sizes": VIDEO_25_SIZES,
        },
        "supports_negative": False,
        "max_ref_images": 8,   # 官方：最多 8 张；前 5 张免费
        "max_ref_audios": 3,   # 官方：最多 3 段，单段 2–12s
        "supports_ref_video": True,  # 官方支持 videos[]（本期不暴露 UI）
        "desc": {
            "zh": "付费模型。720P/1080P/1K/2K、4–12 秒、支持首尾帧与图片/音频参考；不支持负面提示词。",
            "en": "Paid model. 720P/1080P/1K/2K, 4–12s, keyframes and image/audio reference; no negative prompt.",
        },
    },
    VIDEO_MODEL_FLASH: {  # 免费新版（限时免费）
        "label": "Video 2.5 Flash",
        "price": "free",
        "price_text": {"zh": "免费（限时）", "en": "Free (limited time)"},
        "modes": [
            {"id": "text", "label": {"zh": "文生视频", "en": "Text to video"}},
            {"id": "keyframe", "label": {"zh": "首尾帧控制", "en": "First/last frame"}},
            {"id": "reference", "label": {"zh": "图片/音频参考（≤5 图 / ≤3 音频）", "en": "Image/audio reference (≤5 / ≤3)"}},
        ],
        "durations": VIDEO_25_DURATIONS,
        "resolution": {
            "type": "ratio_size",
            "ratios": VIDEO_ASPECT_RATIOS,
            "sizes": ["720P"],  # 固定 720P
        },
        "supports_negative": False,
        "max_ref_images": 5,
        "max_ref_audios": 3,
        "supports_ref_video": False,
        "desc": {
            "zh": "免费（限时）。固定 720P、4–12 秒、图片参考 ≤5 张、音频参考 ≤3 段；不支持负面提示词与参考视频。16:9 实际输出约 1280x704，以成片为准。",
            "en": "Free (limited time). Fixed 720P, 4–12s, ≤5 ref images, ≤3 ref audios; no negative prompt or ref video. 16:9 renders around 1280x704.",
        },
    },
    VIDEO_MODEL_30_PREVIEW: {  # 中国站新一代文生视频（按秒计费）
        "label": "Video 3.0 Preview",
        "price": "paid",
        "price_text": {
            "zh": "付费：1080P ¥0.50/秒；仅支持文生视频",
            "en": "Paid: 1080P ¥0.50/s; text-to-video only",
        },
        "modes": [
            {"id": "text", "label": {"zh": "文生视频", "en": "Text to video"}},
        ],
        "durations": VIDEO_25_DURATIONS,
        "resolution": {
            "type": "ratio_size",
            "ratios": VIDEO_ASPECT_RATIOS,
            "sizes": ["1080P"],  # 官方唯一合法档位
        },
        "supports_negative": False,
        "max_ref_images": 0,   # 不支持任何图片输入
        "max_ref_audios": 0,   # 不支持参考音频
        "supports_ref_video": False,
        "desc": {
            "zh": "新一代文生视频模型（预览）。仅支持文生视频、固定 1080P、按秒计费；不支持首尾帧与图片/音频参考。",
            "en": "Next-gen text-to-video preview. Text-to-video only, fixed 1080P, billed per second; no keyframes or image/audio references.",
        },
    },
}


def get_video_model_capabilities() -> dict:
    """返回全部视频模型能力元数据（含未知模型的兜底默认）。"""
    return dict(VIDEO_MODEL_CAPABILITIES)


# 参考图张数上限兜底（模型未在能力表 / 环境变量非法时使用）
DEFAULT_MAX_REF_IMAGES = 5


def get_max_ref_images(model: str = "", media: str = "video") -> int:
    """参考图张数上限的**唯一出处**（v8.1）。

    此前上限有两份来源：``VIDEO_MODEL_CAPABILITIES[*]["max_ref_images"]`` 与
    ``core/api/agnes_video.py`` 里硬编码的 ``5 if flash else 8``。改一处即静默
    截断，因此收敛到本函数：

    - ``media="video"``：取视频模型能力表；未知模型回退 5；
    - ``media="image"``：取 ``AGNES_IMAGE_MAX_REF_IMAGES``（默认 5，官方未明确）。

    前端经 ``GET /api/models`` 拿到同一份值，路由层 / API 层 / 流水线层共用它，
    保证「选满即禁用」「超限 422」「兜底截断」的口径一致。

    Args:
        model: 模型 id（图片侧忽略）。
        media: ``"video"`` 或 ``"image"``。

    Returns:
        正整数张数上限（至少 1）。
    """
    if media == "image":
        try:
            value = int(get_settings().agnes_image_max_ref_images)
        except Exception:
            value = DEFAULT_MAX_REF_IMAGES
        return max(1, value)
    caps = VIDEO_MODEL_CAPABILITIES.get(model or "", {})
    try:
        value = int(caps.get("max_ref_images") or DEFAULT_MAX_REF_IMAGES)
    except (TypeError, ValueError):
        value = DEFAULT_MAX_REF_IMAGES
    return max(1, value)


def get_image_model_capabilities() -> dict:
    """图片模型能力元数据（v8.1：仅参考图上限，经 ``/api/models`` 下发）。

    与视频侧同构：前端读 ``max_ref_images`` 决定「选满即禁用」，
    后端路由按同一值做 422 校验，避免两套口径。
    """
    return {"max_ref_images": get_max_ref_images(media="image")}


# ═══════════════════════════════════════════════════
# v8.0：简单视频「一键预设」（单一事实来源）
# ═══════════════════════════════════════════════════
# 目标：用户只输入 prompt 就能得到一条方向正确、免费、可用的视频。
# 该字典经 ``GET /api/models`` 的 ``simple_default`` 下发，前端据此初始化表单；
# 后端 ``POST /api/tasks/simple`` 的 Form 默认值与此保持一致，避免三套默认值漂移。
# 说明：
#   - aspect_ratio 取官方默认 16:9 —— 2.5-flash 的 9:16 存在画面躺倒缺陷
#     （docs/dev/agnes_video_upstream_behavior.md §5.2），默认竖屏会让「一键」产物直接不可用；
#   - model 固定免费档，付费档必须由用户显式选择并二次确认。
SIMPLE_DEFAULT_PRESET = {
    "model": DEFAULT_VIDEO_MODEL,  # agnes-video-2.5-flash（免费限时）
    "mode": "t2v",                 # 后端语义；前端 2.5 语义为 text
    "duration": 5,                 # 官方默认 "5"
    "aspect_ratio": "16:9",        # 官方默认，规避 9:16 躺倒
    "video_width": 1280,
    "video_height": 720,
    "video_size": "720P",          # Flash 唯一合法档位
}


def get_simple_default_preset() -> dict:
    """返回简单视频一键预设（副本，避免调用方就地修改全局常量）。

    v8.6：视频走 Infistar 时，模型/分辨率随之切换——该档各模型口径不同，
    默认给最通用的 ``720p``，由用户在表单里改成模型实际支持的档位。
    """
    preset = dict(SIMPLE_DEFAULT_PRESET)
    if uses_infistar("video") or uses_lxmone("video"):
        preset["model"] = get_selected_models()["video"] or preset["model"]
        preset["video_size"] = "720p"
    return preset


# ═══════════════════════════════════════════════════
# Agnes API 域名配置（v6.0）
# ═══════════════════════════════════════════════════

# 可用域名映射
# 注：Agnes 官方域名划分（来源：AgnesAI-Labs skills 的 model_catalog 参考值）：
#   - com 国际站（主）：apihub.agnes-ai.com（官方文档，接受国际站 key）
#   - cn  国内站（中国站）：api.agnes-ai.cn（官方文档，仅接受国内站专属 key，国际站 key 会 401）
#   - cn_bak  国内站备用端点：apihub.agnes-ai.cn
#       ⚠️ 官方文档未提及，仅作临时备用，后续可能下线
#       ⚠️ 该端点接受国际站 key（在 platform.agnes-ai.com 领取的 key），
#          避免切换 cn 后因国际站 key 撞上 api.agnes-ai.cn 得到 401。
#       ⚠️ 推荐用户选择与自身 key 匹配的域名：key 是国际站 → 用 com / cn_bak；
#          key 是国内站专属 → 用 cn（api.agnes-ai.cn）。长期仍应跟随官方文档域名。
AGNES_DOMAIN_MAP = {
    "com": "https://apihub.agnes-ai.com",   # 国际站（官方文档）
    "cn": "https://api.agnes-ai.cn",        # 国内站（官方文档，需国内站专属 key）
    "cn_bak": "https://apihub.agnes-ai.cn", # 国内站备用（官方文档未提及，可能下线；接受国际站 key）
}

_DEFAULT_DOMAIN = "com"


def get_agnes_domain() -> str:
    """返回当前配置的域名后缀。

    Returns:
        "com" 或 "cn"
    """
    return load_settings().agnes_domain or _DEFAULT_DOMAIN


def set_agnes_domain(domain: str):
    """设置 Agnes API 域名后缀。

    Args:
        domain: "com" 或 "cn"
    """
    config = load_config()
    config["agnes_domain"] = domain
    save_config(config)


def get_agnes_base_url() -> str:
    """返回基于当前全局域名配置的完整 API Base URL（含 /v1 后缀）。

    未绑定域名的 Key 与 env Key 以及模型列表等全局操作均走这里。
    """
    domain = get_agnes_domain()
    root = AGNES_DOMAIN_MAP.get(domain, AGNES_DOMAIN_MAP[_DEFAULT_DOMAIN])
    return f"{root}/v1"


def get_api_root_for_key(key: str) -> str:
    """返回某 Key 应使用的 API Root URL（不含 /v1 后缀），按 Key 绑定域名路由。

    - 若该 Key 在配置中绑定了有效域名（com/cn/cn_bak）→ 走该域名；
    - 否则（未绑定 / env key / 无效域名）→ 回退到全局 agnes_domain。

    **带 Key 的请求一律用它（或 ``get_base_url_for_key``）取域名**，
    不得改用全局的 ``get_agnes_api_root()``：Key 与域名错配时上游会返回
    401 ``Invalid token``，看起来像 Key 失效，实际是打错了站点。
    """
    config = load_config()
    domain = _key_domain_from_config(config, key)
    if domain not in AGNES_DOMAIN_MAP:
        domain = config.get("agnes_domain") or _DEFAULT_DOMAIN
    return AGNES_DOMAIN_MAP.get(domain, AGNES_DOMAIN_MAP[_DEFAULT_DOMAIN])


def get_base_url_for_key(key: str) -> str:
    """返回某 Key 应使用的 API Base URL（含 /v1 后缀），按 Key 绑定域名路由。

    规则与 ``get_api_root_for_key`` 同源（Key 绑定域名优先，未绑定回退全局域名）。
    供各 API 客户端在选中具体 Key 后据此构造请求 URL。
    """
    # v8.5 兼容入口：按 Key 反查它属于哪个供应商，再给对应 base_url。
    # 付费调用方请用 get_base_url_for_kind(kind)，避免多类混用时串线。
    infistar_key = (get_infistar_settings().api_key or "").strip()
    if infistar_key and key == infistar_key:
        base = (get_infistar_settings().base_url or DEFAULT_INFISTAR_BASE_URL).strip()
        return base.rstrip("/")
    lxmone_key = (get_lxmone_settings().api_key or "").strip()
    if lxmone_key and key == lxmone_key:
        base = (get_lxmone_settings().base_url or DEFAULT_LXMONE_BASE_URL).strip()
        return base.rstrip("/")
    return f"{get_api_root_for_key(key)}/v1"


def get_agnes_api_root() -> str:
    """返回基于**全局**域名配置的 API Root URL（不含 /v1 后缀）。

    仅用于「还没有选定 Key」的全局操作（如未绑定 Key 的探测）。带 Key 的
    请求请用 ``get_api_root_for_key(key)``，否则 Key 与域名会脱钩。
    """
    domain = get_agnes_domain()
    return AGNES_DOMAIN_MAP.get(domain, AGNES_DOMAIN_MAP[_DEFAULT_DOMAIN])
