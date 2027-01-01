"""core.api.key_manager — 多 API Key 统一轮换（KeyRing 单例）

职责：
1. 基于 get_api_keys() 惰性初始化；Key 变更后 reset_key_ring() 重建
2. next(): 普通请求轮转（round-robin，原子计数，均匀分摊配额）
3. rotate(): 429 时强制切到下一个 Key（供换 Key 重试）
4. has_multiple() / __len__: 供限速器配额与重试策略判断
5. mark_auth_failed() / auth_failures(): 401 认证失败的**归因登记**（只记录）

关于 401 归因登记（v7.1）：
    上游 401（Invalid token）的**判定与归因收口在本模块**，流水线只负责上报事实。
    登记表是纯粹的观测数据：``next()`` / ``rotate()`` / ``_keys`` 一律不读它，
    因此**不剔除 Key、不降权、不改变轮转顺序**——Key 池的唯一写入口仍是
    ``set_api_keys`` / ``delete_api_key``（用户在前端配置页自行决定删除）。
    记录随 ``reset_key_ring()``（保存/删除 Key 后）与进程重启清零，与
    ``core/api/error_collector.py`` 的内存聚合语义一致。

用法::

    from core.api.key_manager import get_key_ring, reset_key_ring

    key = get_key_ring().next()
    get_key_ring().rotate()   # 429 换 Key
"""
import hashlib
import itertools
import logging
import os
import secrets
import threading
import time
from typing import Optional

from core.config import CONFIG_DIR, get_api_keys, get_api_root_for_key

logger = logging.getLogger(__name__)

#: Key 指纹盐文件：首次计算指纹时随机生成并持久化到配置目录（0600）。
#: 盐本身不是秘密，但**必须不可预测**（python:S2053）：写死的常量会被判为
#: 「可预测盐」。随机化后同一安装内指纹保持稳定（``video_key_hints`` 依赖它
#: 做 Key 归属回查），仅在配置目录丢失/切换时变化。
_KEY_FP_SALT_FILE = os.path.join(CONFIG_DIR, "key_fingerprint_salt")
_KEY_FP_SALT_BYTES = 32
_KEY_FP_SALT: Optional[bytes] = None
_KEY_FP_SALT_LOCK = threading.Lock()

#: PBKDF2 迭代次数（与 ``config_routes._KEY_ID_PBKDF2_ITERATIONS`` 对齐，
#: 单次约 15ms）。静态扫描要求「作用于敏感数据」的哈希必须是计算昂贵型，
#: HMAC-SHA256 同样会被 ``py/weak-sensitive-data-hashing`` 标记。
_KEY_FP_ITERATIONS = 100_000

#: key → 指纹缓存：同一把 Key 只做一次昂贵哈希（日志每跳都会调用）。
#: 只保存在内存（进程内已有明文 Key 池），不落盘、不新增泄漏面。
_KEY_FP_CACHE: dict = {}
_KEY_FP_CACHE_MAX = 16


def _load_or_create_salt() -> bytes:
    """读取本安装的指纹盐；不存在时用 ``secrets`` 生成并落盘。

    只读文件系统或落盘失败时退化为**进程内随机盐**：指纹仍然不可预测，
    代价是重启后与已落盘的 ``video_key_hints`` 不匹配，回退到 v7.8 的
    「404 归属探测」。

    Returns:
        至少 16 字节的随机盐。
    """
    try:
        with open(_KEY_FP_SALT_FILE, "rb") as fh:
            salt = fh.read(_KEY_FP_SALT_BYTES)
        if len(salt) >= 16:
            return salt
    except OSError:
        pass

    salt = secrets.token_bytes(_KEY_FP_SALT_BYTES)
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        fd = os.open(_KEY_FP_SALT_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        # 并发首启：另一进程已写入，读取它的值以保证进程间指纹一致
        try:
            with open(_KEY_FP_SALT_FILE, "rb") as fh:
                return fh.read(_KEY_FP_SALT_BYTES) or salt
        except OSError:
            return salt
    except OSError:
        logger.debug("[KeyFp] fingerprint salt is not persistable; using a process-local salt")
        return salt
    with os.fdopen(fd, "wb") as fh:
        fh.write(salt)
    return salt


def _fingerprint_salt() -> bytes:
    """返回本安装的指纹盐（首次调用时惰性生成，之后复用内存值）。"""
    global _KEY_FP_SALT
    if _KEY_FP_SALT is not None:
        return _KEY_FP_SALT
    with _KEY_FP_SALT_LOCK:
        if _KEY_FP_SALT is None:
            _KEY_FP_SALT = _load_or_create_salt()
    return _KEY_FP_SALT


def key_fingerprint(key: str) -> str:
    """API Key 的短指纹（PBKDF2-HMAC-SHA256 前 16 位十六进制，带随机盐）。

    日志里需要区分「这一跳用的是哪把 Key」时**只能打印指纹**：明文 Key 的
    任何片段（首 8 / 尾 4）都属于敏感信息，落进日志即视为泄漏
    （CodeQL ``py/clear-text-logging-sensitive-data``）。指纹不可反推明文，
    同一把 Key 的指纹稳定，足够人眼与多 Key 排查对照。

    算法选择：PBKDF2-HMAC-SHA256（10 万次迭代，与配置页的 Key ID 同参数）
    ＋**每安装随机盐**（首次使用时生成并写入配置目录）。静态扫描要求作用于
    敏感数据的哈希必须是计算昂贵型——裸 SHA-256 与 HMAC-SHA256 都会被
    ``py/weak-sensitive-data-hashing`` 判为弱哈希；盐则必须不可预测，写死
    常量会被 ``python:S2053`` 判为漏洞。指纹只在首次计算，之后命中内存缓存，
    日志路径上无重复开销。

    兼容性：盐随安装持久化，所以同一安装内指纹稳定；早期版本落盘的
    ``video_key_hints`` 用的是裸 SHA-256（或固定盐），与当前指纹不匹配时会
    退回 v7.8 的「404 归属探测」（见 ``AgnesVideoAPI._probe_owner_key``），
    单 Key 场景无影响。

    Args:
        key: 明文 API Key（可为空）。

    Returns:
        16 位十六进制指纹；空 key 返回 ``"-"``。
    """
    if not key:
        return "-"
    cached = _KEY_FP_CACHE.get(key)
    if cached:
        return cached
    fp = hashlib.pbkdf2_hmac(
        "sha256", key.encode("utf-8"), _fingerprint_salt(), _KEY_FP_ITERATIONS
    ).hex()[:16]
    if len(_KEY_FP_CACHE) >= _KEY_FP_CACHE_MAX:
        _KEY_FP_CACHE.pop(next(iter(_KEY_FP_CACHE)), None)
    _KEY_FP_CACHE[key] = fp
    return fp


class KeyRing:
    def __init__(self, keys: list, *, infistar_base_url: str = "", provider_id: str = ""):
        if not keys:
            raise ValueError("KeyRing requires at least one key")
        self._keys = list(keys)
        # Third-party single-key gateway (Infistar / lxmone); Agnes routes per key domain.
        self.infistar_base_url = infistar_base_url
        self.provider_id = provider_id or ("infistar" if infistar_base_url else "agnes")
        self._count = itertools.count()
        self._lock = threading.Lock()
        # rotate() 钉住的下一个 Key 索引：rotate 后紧接的 next() 必须返回该 Key
        # （此前 rotate 与 next 共享递增计数，rotate 消费一个序号后 next 取模
        #  又回到原 Key，导致 429 换 Key 重试实际仍用旧 Key）
        self._force_next: Optional[int] = None
        # 401 归因登记：{Key 明文: {"count", "status", "domain", "first_at", "last_at", "message"}}
        # 仅供观测/前端展示，不参与任何选 Key 决策
        self._auth_failures: dict = {}

    def next(self) -> str:
        """轮转取下一个 Key（普通请求调用，均匀分摊）。"""
        with self._lock:
            if self._force_next is not None:
                idx = self._force_next
                self._force_next = None
                return self._keys[idx]
            return self._keys[next(self._count) % len(self._keys)]

    def rotate(self) -> str:
        """强制切换到下一个 Key（429 换 Key 重试调用）。

        递增计数返回下一个 Key，并记录为 ``_force_next``，确保紧随其后的
        ``next()``（即重试请求的 ``_auth_headers()``）真的使用新 Key，
        之后恢复正常 round-robin。
        """
        with self._lock:
            idx = next(self._count) % len(self._keys)
            self._force_next = idx
            return self._keys[idx]

    @property
    def keys(self) -> list:
        return list(self._keys)

    def has_multiple(self) -> bool:
        return len(self._keys) > 1

    def __len__(self) -> int:
        return len(self._keys)

    def describe(self) -> str:
        """日志用：key#2/3 等。"""
        return f"key#{next(self._count) % len(self._keys) + 1}/{len(self._keys)}"

    # ── 401 归因登记（v7.1）：只记录事实，不影响选 Key ──────────────

    def mark_auth_failed(self, key: str, *, status: int = 401,
                         domain: str = "", message: str = "") -> dict:
        """登记一次上游认证失败（401）。**不改变 Key 池与轮转。**

        Args:
            key: 触发失败的 Key（调用方从 ``next()`` / ``rotate()`` 取得）。
            status: 上游 HTTP 状态码（当前仅 401）。
            domain: 该次请求实际使用的域名后缀（''=全局域名），用于归因
                「Key 与域名不匹配」。
            message: 上游返回的可读描述（来自 ``_upstream_error``）。

        Returns:
            该 Key 的累计登记记录（含 count / first_at / last_at）。
        """
        now = time.time()
        with self._lock:
            rec = self._auth_failures.get(key)
            if rec is None:
                rec = {
                    "count": 0, "status": status, "domain": domain,
                    "first_at": now, "last_at": now, "message": message,
                }
                self._auth_failures[key] = rec
            rec["count"] += 1
            rec["status"] = status
            rec["domain"] = domain or rec.get("domain", "")
            rec["last_at"] = now
            if message:
                rec["message"] = message
            snapshot = dict(rec)
            # 日志标签按位置只读计算：不能用 describe()——它会推进轮转计数，
            # 那样 401 上报就间接改变了后续选 Key，违背「执行中不调整」
            label = (
                f"key#{self._keys.index(key) + 1}/{len(self._keys)}"
                if key in self._keys else "key#(不在池内)"
            )
        # 只打日志，不触发任何池调整；用户据配置页提示自行决定是否删除该 Key
        # 日志不拼接 domain：它由 get_api_key_domains() 返回、数据流源自 API Key
        # 配置，CodeQL py/clear-text-logging-sensitive-data 会判为明文泄露敏感数据。
        # 域名归因已存入登记表并由配置页下发，日志无需重复（同 config_routes.py 先例）。
        logger.warning(
            f"[KeyAuth] {label} 认证失败 (HTTP {status}): "
            f"{message or 'invalid token'} "
            f"— 已登记第 {snapshot['count']} 次，请在配置页确认是否移除该 Key"
        )
        return snapshot

    def auth_failures(self) -> dict:
        """返回全部 401 归因登记（Key 明文 → 记录副本）。

        调用方（配置路由）负责按 ``_key_id`` 映射到掩码列表；本方法不泄露
        Key 明文给前端。
        """
        with self._lock:
            return {k: dict(v) for k, v in self._auth_failures.items()}

    def clear_auth_failures(self, key: Optional[str] = None) -> None:
        """清空归因登记（``key=None`` 时清全部）。供 Key 变更/单测复位调用。"""
        with self._lock:
            if key is None:
                self._auth_failures.clear()
            else:
                self._auth_failures.pop(key, None)


_instance: KeyRing | None = None
_lock = threading.Lock()


def get_key_ring() -> KeyRing:
    """获取全局 KeyRing（线程安全单例，惰性初始化）。"""
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                keys = get_api_keys()
                if not keys:
                    raise RuntimeError(
                        "No Agnes API Key configured (AGNES_API_KEY or config api_key)"
                    )
                _instance = KeyRing(keys)
                logger.info(f"[KeyManager] KeyRing 初始化: {len(keys)} 个 Key")
    return _instance


def reset_key_ring() -> None:
    """Key 变更后重建 KeyRing（配合 set_api_keys / delete_api_key）。"""
    global _instance, _lxmone_instance, _lxmone_key
    with _lock:
        _instance = None
    with _lxmone_lock:
        _lxmone_instance = None
        _lxmone_key = ""


def _reset_and_reload() -> KeyRing:
    """重建 KeyRing 并返回新实例（供 set_api_keys 后调用）。"""
    reset_key_ring()
    return get_key_ring()


# ── v8.4：通道感知的 KeyRing（Agnes 免费档 / Infistar / lxmone）────────────
_infistar_instance: KeyRing | None = None
_infistar_key: str = ""
_infistar_lock = threading.Lock()

_lxmone_instance: KeyRing | None = None
_lxmone_key: str = ""
_lxmone_lock = threading.Lock()


def request_base_url(ring: KeyRing, key: str) -> str:
    """按取出 Key 的池决定供应商，不用 Key 字符串反猜（#269）。"""
    return getattr(ring, "infistar_base_url", "") or f"{get_api_root_for_key(key)}/v1"


def _get_infistar_ring() -> KeyRing:
    """同时绑定 Key 与网关；修改配置后不影响持有旧池的在途请求。"""
    from core.config import PROVIDER_INFISTAR, get_infistar_settings

    settings = get_infistar_settings()
    key = (settings.api_key or "").strip()
    if not key:
        raise RuntimeError("Infistar provider requires an API key")
    base = settings.base_url.strip().rstrip("/")
    global _infistar_instance, _infistar_key
    with _infistar_lock:
        if (_infistar_instance is None or _infistar_key != key
                or _infistar_instance.infistar_base_url != base):
            _infistar_instance = KeyRing(
                [key], infistar_base_url=base, provider_id=PROVIDER_INFISTAR,
            )
            _infistar_key = key
        return _infistar_instance


def _get_lxmone_ring() -> KeyRing:
    """Single-key ring bound to the configured ``lxmone`` gateway."""
    from core.config import PROVIDER_LXMONE, get_lxmone_settings

    settings = get_lxmone_settings()
    key = (settings.api_key or "").strip()
    if not key:
        raise RuntimeError("lxmone provider requires an API key")
    base = settings.base_url.strip().rstrip("/")
    global _lxmone_instance, _lxmone_key
    with _lxmone_lock:
        if (_lxmone_instance is None or _lxmone_key != key
                or _lxmone_instance.infistar_base_url != base):
            _lxmone_instance = KeyRing(
                [key], infistar_base_url=base, provider_id=PROVIDER_LXMONE,
            )
            _lxmone_key = key
        return _lxmone_instance


def get_kind_key_ring(kind: str) -> KeyRing:
    """返回某一类型（text / image / video）应使用的 KeyRing（v8.5）。

    三类各自独立选供应商：走 infistar / lxmone 的那一类用该供应商自己的单 Key Ring，
    其余仍走 Agnes 多 Key 池。**不能**再按「全局是否有付费」一刀切——
    否则「只有视频付费」时，文本也会拿第三方 Key 去打 Agnes 端点。
    """
    from core.config import uses_infistar, uses_lxmone

    if uses_infistar(kind):
        return _get_infistar_ring()
    if uses_lxmone(kind):
        return _get_lxmone_ring()
    return get_key_ring()


def get_lane_key_ring() -> KeyRing:
    """兼容旧接口：任一类走第三方内置供应商时返回其 Ring（新代码请用 get_kind_key_ring）。

    - ``agnes``：既有全局 KeyRing（多 Key 轮换，行为不变）；
    - ``infistar`` / ``lxmone``：单 Key Ring（该通道自己的 Key），**不读取 Agnes Key 池**。

    Raises:
        RuntimeError: 第三方供应商已启用但没有配置 Key。
    """
    from core.config import any_lxmone_selected, is_infistar_lane

    if is_infistar_lane():
        return _get_infistar_ring()
    if any_lxmone_selected():
        return _get_lxmone_ring()
    return get_key_ring()
