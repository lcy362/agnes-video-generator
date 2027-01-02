# 共享知识（按需参考）

> 原 `AGENTS.md` §六，现按需查阅：**只在改动涉及对应主题时读该节**。
> 上游接口实测以 [agnes_video_upstream_behavior.md](../../agnes_video_upstream_behavior.md) 为准；本文件是口径摘要与需要遵守的约定。角色入口见 [AGENTS.md](../../../../AGENTS.md)。

## 日志前缀

| 前缀 | 模块 |
|------|------|
| `[Startup]` / `[Resume]` / `[Stop]` | server.py 生命周期 |
| `[Workspace]` / `[Concurrency]` / `[Preview]` | server.py 工作区 / 并发 / 音色试听 |
| `[Pipeline]` | 流水线通用（BasePipeline） |
| `[MultiScene]` | multi_scene.py |
| `[Simple]` / `[Creative]` / `[Manuscript]` / `[Anchor]` / `[Poetry]` | 各流水线 |
| `[EndFrame]` / `[Keyframes]` | 尾帧 / 关键帧处理 |
| `[TTS]` / `[Subtitle]` / `[Voices]` | tts.py / subtitle.py / voices.py |
| `[Compositor]` | compositor / concatenator / processor |
| `[Watermark]` | watermark.py |
| `[Image]` / `[AgnesImage]` / `[AgnesVideo]` / `[AgnesChat]` | 图片流程 / 各 API 模块 |
| `[RateLimiter]` / `[ErrorCollector]` / `[Diagnostics]` | rate_limiter.py / error_collector.py / task_routes.py 诊断端点 |
| `[KeyAuth]` | key_manager.py 401 归因登记（只记录，不剔除 Key） |
| `[Artifacts]` | artifacts.py |
| `[TaskManager]` | task_manager.py |
| `[Screenwriter]` | screenwriter 包 |

## 错误处理与全局限速

| 场景 | 策略 |
|------|------|
| 全局限速 | `core/api/rate_limiter.py` 双令牌桶：**共享桶** `get_rate_limiter()`（Chat / Image / 上传 / 轮询，速率 = 20 × Key 数 × 0.8 次/分钟，`AGNES_RATE_LIMIT` 可覆盖）+ **视频提交独立桶** `get_video_submit_limiter()`（1 × Key 数 次/分钟，`AGNES_VIDEO_RATE_LIMIT` 可覆盖）；配额随 `KeyRing` Key 数缩放，`set_api_keys()` 后经 `reset_rate_limiter()` 即时生效 |
| LLM Chat | 走共享重试封装（下方「上游重试两轨模型」），间隔基数 15s |
| 图片生成 | 走共享重试封装，间隔基数 20s |
| 图片上传 | 走共享重试封装，间隔基数 30s |
| 视频提交 | 走共享重试封装，间隔基数 30s，走视频提交独立桶 |
| 上游重试（两轨模型） | 所有上游调用的重试统一收敛到 `core/api/retry_policy.py` 的**两条轨道**：<br>• **忙轨**＝429 / **所有 503**（含 body 无 code 的裸 503）/ 队列类 code（`video_queue_full`、`fail_to_fetch_task`）→ **首跳 0s 贴着限流**（每轮先 `acquire` 再发请求，人工等待与令牌桶等待是接力守恒，首跳不叠人工退避＝真实间隔就是桶配额下限）+ 之后**固定间隔**（不逐级加长，“勤敲”）+ **次数**封顶（v7.2 由总时长预算改为次数）。次数：视频 `AGNES_VIDEO_BUSY_RETRY_ATTEMPTS`（默认 15，单 Key 15×60s ≈ 旧 900s 窗口）、图片/上传/Chat `AGNES_BUSY_RETRY_ATTEMPTS`（默认 None＝各 provider 默认：图片 15、上传 10、Chat 20）。固定间隔＝各 provider 基数（视频 30s＋0–30s 抖动、上传 30s、图片 20s、Chat 15s）。<br>• **故障轨**＝非忙 5xx / 超时 / 连接错误 → 间隔 `base×(n+1)` **逐级加长**（“少敲”）+ **次数**封顶（视频 5、图片 4、Chat 3、上传 3）。<br>• 多 Key 下 429 先换 Key 立即重试（不 sleep、不计入退避）；忙轨耗尽时，队列类 code 抛 `AgnesQueueFullError`（结构化，供 UI 22 语言渲染），429/裸 503 抛通用技术报错。 |
| 快速重试模式（v7.7） | 视频提交连续 2 次忙信号后，任务状态 `fast_retry.available=true`，进度页出现开关；用户开启后按 `max(0.5, 60/x)` 秒连打（**跳过视频提交令牌桶**、**不消耗常规忙轨次数**），提交成功 / 到达 y 分钟 / 用户关闭 → 回常规忙轨（剩余次数继续用）。隔离性：`AgnesVideoAPI.fast_retry_hook` 默认 `None`，未注入时忙轨行为与 v7.2 完全一致；`retry_policy` 与令牌桶配置均不改。开关 `AGNES_FAST_RETRY_PER_MINUTE`（默认 30）/ `AGNES_FAST_RETRY_MINUTES`（默认 3）；端点 `POST /api/tasks/{id}/fast-retry`。**付费档不提供快速重试**（Infistar 整档，或能力表 `price=paid` 的 `agnes-video-2.5`）：`core/config.py::fast_retry_suppressed` 判定，钩子不置 `available`、端点开启直接 400 `fast_retry.paid_disabled`、进度页与设置页整块隐藏。见 `docs/plans/v7.7/fast_retry_PRD.md` |
| 模型槽位（v8.6） | `set_selected_models` 按该类型当前供应商分流：走 Infistar 的类型写 `infistar.models`，Agnes 的类型写 `models.<kind>`，两边互不覆盖（切回免费档时免费模型仍在）；读取统一走 `core/config.py::lane_model(kind)`（`get_selected_models()` 与 `resolve_text_chat()` 同源）。前端生成页与设置页写的是同一个 `appState.models.<kind>`，改完都落这两处槽位之一。 |
| 401（Invalid token） | **只登记归因**（`[KeyAuth]`，收口在 `key_manager.py`），**不换 Key、不重试、不改池**；该 Key 是否删除由用户在配置页自行决定，用户不处理则保持原有报错 |
| 视频轮询 | 保持「探测循环」语义，**不套两轨**：自适应间隔 20s 起步、每 5 次 +5s、上限 60s；404 视为「任务未就绪」中间态（不消耗连续失败配额）；连续 10 次请求失败放弃；整体超时 1800s。**Key 与域名严格配对 + 任务级 Key 绑定（v7.3）**：带 Key 的请求，域名一律由「这次用的 Key」决定（`get_api_root_for_key(key)` / `get_base_url_for_key(key)`），**禁止**用全局 `get_agnes_api_root()` 拼带 Key 的 URL；视频任务提交时记录所用 Key（`AgnesVideoAPI.key_for_task`），`wait_for_video` / `_poll_task` 全程复用同一把 Key，**429 也不换 Key**（换 Key 可能打错站点 → 401 `Invalid token`，或看不到任务 → 404）；轮询侧 401 同样进 `[KeyAuth]` 归因登记。进程重启后绑定丢失 → 本次轮询固定一把 Key 并打 WARNING。详见 `docs/dev/agnes_video_upstream_behavior.md` §8 |
| 报错收集 | `error_collector.py` 记录失败调用的 prompt / 错误类型 / 详情至工作目录 `error_logs/` |
| GA 埋点（接口报错趋势） | `error_collector.py` 将带 `status_code` 的报错按 task_id **内存聚合**（`get_task_upstream_errors`，故意不写 task_state.json——流水线 TaskManager 缓存快照会整份覆盖落盘）；`GET /api/tasks/{id}` 合并下发 `upstream_errors`，前端 `useProgress.ts` 轮询上报 GA `api_error` 事件（按 status_code/model_type/api_method 做趋势）——**v8.2.3 起降噪**：同一签名只发一条「首错」（aggregated=false），其后增量攒到 5 分钟 / 任务终态 / 页面隐藏时折成一条「汇总」（aggregated=true，count=累计增量，节流实现见 `frontend/src/utils/apiErrorAggregator.ts`）；统计口径改为 `SUM(count)/create_task`，`count` 已由 `setup_ga4.py` 注册为自定义指标；`task_failed` / `create_task_failed` 附带从消息提取的 `status_code`；新维度经 `scripts/setup_ga4.py` 注册。注意：内存聚合重启清零，完整离线趋势以 `error_logs/` 为准。<br>**错峰重试指引（v7.3，v8.2.3 复盘修订）**：前端 `frontend/src/utils/retryWindows.ts` 保存「成功率较高时段」常量（**UTC 小时**存储，现行值＝北京 **21:00–24:00 / 09:00–12:00**，来自 2026-11-17~23 GA 分时段复盘并以 11-02~23 复核：每任务报错 3.6–7.8 与 3.2–10.9，全时段基线 9.65（7 天）/10.93（22 天）；口径为 **SUM(api_error.count)/create_task**，旧的「事件数」口径漏掉首次打开进度页时被静默建基线的历史累计、低估约 40%；旧的 06:00–09:00 窗口实测是全天最差带之一，已废弃）。队列满（后端下发 `current_message_key = error.video.queue_full`）或提交遇 503 时，按**浏览者本地时区**换算展示，不同时区用户看到各自本地时间；多语言 key 为 `error.video.queue_full.window_hint`（22 语言）。更新时段数据只需改该文件的 `RETRY_WINDOWS_UTC`，无需改其他代码。<br>GA4 侧对应报表：**探索 →「接口报错趋势（api_error）」**（媒体资源 video_local，行＝日期+时点 YYYYMMDDhh，**值＝报错次数（即 SUM(count)）**——v8.2.3 已把值列由「事件数」改为「报错次数」，后者才等于真实报错次数；过滤器＝事件名称 完全匹配 `api_error`）。探索报表 Admin API 不支持创建，只能在 GA4 UI 手工建（可用 CDP 驱动已登录 Chrome 完成） |
| PipelineShutdown | 所有流水线统一处理，落盘当前状态 |
| TTS 失败 | 降级为静音 + 字幕 |

> 多 API Key 轮询（`core/api/key_manager.py` KeyRing）与分层限速已于 v5.0 落地：429 换 Key 立即重试，共享桶 / 视频提交桶配额均随 Key 数线性缩放。历史设计细节见 `docs/plans/v5.0/optimization_roadmap.md §1`（该路线图已废弃，仅作存档）。

## 向后兼容

- `TaskManager.load()` 自动将无 `task_type` 字段的旧数据识别为 `CreativeVideoTask`。
- 旧 `task_state.json` 字段名保持不变。
- 兼容别名模块（重导出真实类，如 `VideoPipeline = CreativeVideoPipeline`），**非废弃空文件，勿删**。

## API 响应格式

```json
// 成功
{"ok": true, "task_id": "...", ...}

// 失败
HTTPException(status_code=4xx/5xx, detail="...")
```

## 内部进度事件结构（WSMessage）

`WSMessage` 是流水线通过 `BasePipeline._emit` 产生的进度事件结构，落盘到任务状态供前端轮询读取（**无 WebSocket 推送**）：

```json
{
  "type": "progress",
  "task_id": "...",
  "step": "video_split",
  "status": "running",
  "message": "正在拆分文本...",
  "progress": 0.3,
  "data": {"current": 2, "total": 5}
}
```

## 视频-音频同步策略

```python
final_duration = max(audio_duration + 1.0, original_video_duration)
# padding ≤ 1 秒，不足时尾帧 freeze
```

创意视频和稿件视频均采用“MoneyPrinterTurbo 方式”：先拼接所有视频片段，再整体叠加一条合并音频 + 一套字幕，避免逐段叠加导致的 padding 累积误差。TTS 输出自动放大 1.5 倍音量以补偿 edge_tts 默认低音量（`audio_overlay.py` 的 `_AUDIO_VOLUME_FACTOR = 1.5`）。

## 稿件拆段算法

```python
def split_manuscript(text: str) -> list[dict]:
    """
    1. 按句号/问号/感叹号拆分为候选句子
    2. 每个句子 est_duration = len(text) / 4.0
    3. 贪心合并：累计时长 ∈ [5, 12] 秒
    4. 长句（> 12s）接受，不拆
    5. 短句（< 5s）合并到前一段
    """
```

## 字幕多行换行算法

```python
def _split_long_text(txt: str, max_chars_per_line: int) -> str:
    """
    1. 检测文本是否含 CJK 字符
    2. CJK 文本：按字符数判断，超过阈值则拆为两行
       - 优先在中间附近的标点符号（，。、；！？）处断开
       - 无标点则在正中间拆分
    3. 非 CJK 文本：按单词数判断，超过阈值按单词拆为两行
    4. max_chars_per_line 动态计算 = (video_width - 40) // fontsize
    """
```

字幕渲染使用 `method="caption"` 替代 `method="label"`，配合 `size=(available_w, None)` 实现宽度约束内的自动换行。

## SRT 细粒度字幕生成

```python
def _generate_fine_srt_from_word_cues(word_cues, max_duration=2.5, max_chars=18):
    """
    1. 将 edge_tts SubMaker 词级 cues 转为 (start, end, text) 三元组
    2. 计算词间停顿（gap）
    3. 贪心分组：按 max_duration 和 max_chars 约束
       - 持续时长超限 → 断开
       - 字符数超限 → 断开
       - 停顿 > 0.4s 且已积累内容 → 断开
    4. 后处理：合并过短的尾部组
    5. 确保每组 ≥ 0.3s，相邻组不重叠
    """
```

> 自 v5.1 起，字幕时间线以 edge_tts `SubMaker.cues`（词级时间戳）为“真值”（`generate_cue_aware_srt`，策略 A 文本锚定 / 策略 B 时间区间兜底），详见 `docs/dev/pipeline_products.md` §1.2。

## CJK 字体回退机制

```python
def resolve_font_path(font: str) -> str:
    """
    优先级：
    1. 绝对路径且存在 → 直接返回
    2. 文件名 → 在 resource/fonts/ 查找
    3. 已知非 CJK 字体名（Arial, Helvetica 等）→ 回退到 STHeitiMedium.ttc
    4. 其他 → 当作系统字体返回
    """
```
