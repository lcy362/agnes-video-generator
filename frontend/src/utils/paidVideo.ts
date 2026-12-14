/**
 * 视频付费判定（单一出处）。
 *
 * 三个地方需要回答「这个视频是不是按次计费」：
 *
 * - 进度页的快速重试面板（`FastRetryPanel.vue`）——付费不提供快速重试；
 * - 设置页的快速重试区块（`ConfigPanel.vue`）——同上，按当前所选模型；
 * - 模型下拉的「付费」标签（`useVideoModelCaps.ts::isPaidTag`）。
 *
 * 三者判定必须一致：任何一处漏判都会让付费模型用上连打，或让免费模型被
 * 误标付费。此前进度页只看能力表 `price`，能力表加载失败时会把
 * `agnes-video-2.5` 当成免费——故把「已知付费模型」兜底也收在这里。
 */

/** 能力表缺失时仍必须认作付费的视频模型。与后端 `VIDEO_MODEL_CAPABILITIES` 的 `price=paid` 同源。 */
export const KNOWN_PAID_VIDEO_MODELS: readonly string[] = ['agnes-video-2.5']

/**
 * 单个视频模型是否付费。
 *
 * 优先用后端下发的能力表（`price`），能力表里没有该模型时回退到已知付费名单。
 *
 * @param model 模型 ID
 * @param caps  `/api/models` 的 `video_capabilities`
 */
export function isPaidVideoModel(
  model: string,
  caps?: Record<string, any> | null,
): boolean {
  const id = (model || '').trim()
  if (!id) return false
  const entry = caps?.[id]
  if (entry && entry.price) return entry.price === 'paid'
  return KNOWN_PAID_VIDEO_MODELS.includes(id)
}

/**
 * 任务级判定：整档付费（Infistar）或所选模型是付费模型。
 *
 * `lane` 用任务快照里的档位（`BaseTaskState.lane`），不是当前设置——
 * 历史任务按建任务时的档位判定，用户中途切档不改变已完成任务的结论。
 * 与后端 `core/config.py::fast_retry_suppressed` 同一口径。
 *
 * @param lane  任务档位（'agnes' / 'infistar'）
 * @param model 任务所用视频模型
 * @param caps  `/api/models` 的 `video_capabilities`
 */
export function isPaidVideoTask(
  lane: string,
  model: string,
  caps?: Record<string, any> | null,
): boolean {
  if ((lane || '').trim().toLowerCase() === 'infistar') return true
  return isPaidVideoModel(model, caps)
}
