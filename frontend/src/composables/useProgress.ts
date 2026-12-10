import { ref, computed } from 'vue'
import { appState } from '@/store'
import { getStepsForType, isStepDoneInState } from '@/steps'
import * as api from '@/api'
import { t, tf, escapeHtml } from '@/i18n'
import { useGa } from './useGa'
import { useArtifacts } from './useArtifacts'
import { useToast } from './useToast'
import { getRetryCount, bumpRetryCount, clearRetryCount } from '@/utils/feedback'
import { queueFullWindowHint } from '@/utils/retryWindows'
import { createApiErrorAggregator, type ApiErrorPayload } from '@/utils/apiErrorAggregator'
import type { TaskState, StepDef, FastRetryState, LongTaskState } from '@/types'

const POLL_INTERVAL = 30000
// v8.0：快速模式期间提高轮询频率，让「已重试次数」实时跳动（后端 1s 粒度落盘）
const FAST_POLL_INTERVAL = 1000

const { trackTaskResultOnce, trackTaskCompletedOnce, trackEvent } = useGa()
const { showToast } = useToast()

// 产物刷新（模块级单例，进度页共享状态）
const { loadArtifacts, scheduleArtifactRefresh } = useArtifacts()

// 进度展示状态
const progressVisible = ref(false)
const progressPct = ref(0)
const progressMessage = ref('')
const resultVideoVisible = ref(false)
const resultVideoSrc = ref('')
// 图片任务（simple_image）的结果是 PNG 而非 MP4：结果区必须换成 <img>，
// 且取图端点用 /api/image/{id}（/api/video/{id} 只认 final_video.mp4，图片任务恒 404）。
const resultIsImage = ref(false)
const steps = ref<StepDef[]>([])
const stepStates = ref<Record<string, 'done' | 'running' | 'pending'>>({})
const failedMessage = ref('')
// v7.3：队列满/上游 503 失败时追加的「错峰重试」指引（按浏览者本地时区渲染，其余失败为空）
const retryWindowHint = ref('')
const taskFailed = ref(false)
// v6.4.8：后端实时环节名（去掉 step_ 前缀）。诊断报告用它而非 taskInfo 快照，
// 避免「同一页面点重试后环节名停留在上一轮」（issue #56/#57：报告 scene_config，
// 实际失败在视频下载环节）。
const liveFailedStep = ref('')
// v6.0 手动模式：当前检查点（暂停等待用户操作时非空）
const awaitingCheckpoint = ref('')
// v6.1 问题反馈：当前任务的重试次数（驱动反馈区渐进展开）
const retryCount = ref(0)
// v6.1：任务未完成但后台无活跃 pipeline → 待续传（展示续传入口）
const needsResume = ref(false)
// v7.7 快速重试模式：后端连续遇到 2 次 503 后置 available，用户开启后 enabled
const fastRetry = ref<FastRetryState | null>(null)
// v8.3 长任务模式：忙轨次数封顶 → 累计等待时长封顶（默认 60 分钟）
const longTask = ref<LongTaskState | null>(null)

let pollTimer: ReturnType<typeof setTimeout> | null = null
// 轮询代际：stopPolling / 切换任务时 +1，旧代际的回调不再续排
let pollGeneration = 0

// 1.7 前端轮询体验：in-flight 守卫 + 连续失败退避提示 + 后台标签页暂停
let pollInFlight = false
let consecutivePollFailures = 0
const connectionLost = ref(false)
const MAX_CONSECUTIVE_POLL_FAILURES = 3

// ── GA api_error 上报（v8.2.3 降噪：首错实时 + 增量汇总）──────────────────
// 后端 error_collector 把上游报错按 status_code|model_type|api_method 内存聚合，
// 进度页每轮轮询拿到的是**累计计数**。旧实现把「本轮增量」直接发一条事件，在快重试
// （每秒轮询、忙轨连打）下一次队列饱和会刷成上百条——2026-11 复盘：api_error 占
// 全部事件 26%、每任务 5.9 条，真实故障率被淹没。
// 现在：每个签名首次增长即时上报（aggregated=false，即「首错」），其后增量攒到
// 5 分钟 / 任务进入终态 / 页面隐藏时折成**一条**汇总（aggregated=true，count=累计增量）。
// 统计口径随之变为 SUM(count)/create_task（count 已在 setup_ga4.py 注册为自定义指标）。
const apiErrorAggregator = createApiErrorAggregator()

function emitApiErrors(payloads: ApiErrorPayload[]) {
  for (const p of payloads) trackEvent('api_error', { ...p })
}

function reportUpstreamErrors(state: TaskState) {
  emitApiErrors(apiErrorAggregator.observe({
    task_id: state.task_id,
    // 后端旧数据可能没有 task_type，沿用页面当前任务类型兜底（与旧口径一致）
    task_type: state.task_type || appState.currentTaskType,
    status: state.status,
    upstream_errors: state.upstream_errors,
  }))
}

/** 页面隐藏 / 卸载时冲掉待汇总的增量，避免关标签页丢数据 */
function flushApiErrors() {
  emitApiErrors(apiErrorAggregator.flush())
}

if (typeof document !== 'undefined') {
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flushApiErrors()
  })
  window.addEventListener('pagehide', flushApiErrors)
}

function resetSteps(taskType: string) {
  steps.value = getStepsForType(taskType)
  const st: Record<string, 'done' | 'running' | 'pending'> = {}
  steps.value.forEach((s) => (st[s.key] = 'pending'))
  stepStates.value = st
}

function markStep(stepKey: string, status: 'done' | 'running' | 'pending') {
  stepStates.value[stepKey] = status
}

function markCompletedStepsFromState(state: TaskState) {
  const taskType = state.task_type || appState.currentTaskType || 'creative'
  // 任务已整体完成 → 全部环节必然是完成态。simple / image 这类没有流水线
  // 步骤字段的任务（后端不落 step_* 状态）否则会一直显示「○ 待执行」。
  const allDone = state.status === 'completed'
  steps.value.forEach((s) => {
    if (allDone || isStepDoneInState(state, s.key, taskType)) {
      markStep(s.key, 'done')
    }
  })
}

function setProgressMessageHtml(html: string) {
  progressMessage.value = html
}

/**
 * v7.0 U1：渲染后端下发的进度/失败消息。
 *
 * 后端只按 zh/en 双基线译好整句，其余 20 语言会回退中文。因此后端同时下发
 * ``current_message_key`` + ``current_message_params``：前端命中该 key 时
 * 用自己的 22 语言文案渲染；未命中（旧后端 / 未覆盖的 key）时回退
 * ``current_message``，行为与升级前一致。
 */
function renderBackendMessage(state: TaskState): string {
  const key = state.current_message_key || ''
  if (key) {
    const rendered = tf(key, state.current_message_params || {})
    // tf 未命中会原样返回 key —— 此时必须回退，不能把 key 显示给用户
    if (rendered !== key) return rendered
  }
  return state.current_message || ''
}

/**
 * v7.3：失败消息落地（队列满时附带「错峰重试」指引）。
 *
 * 后端下发 `error.video.queue_full` 时会带 status/code/waited 参数；这里额外
 * 给出成功率较高的时段建议，时段按浏览者所在时区换算（多时区自适应）。
 */
function applyFailedMessage(state: TaskState) {
  failedMessage.value = renderBackendMessage(state) || t('genFailedMsg')
  retryWindowHint.value =
    state.current_message_key === 'error.video.queue_full' ? queueFullWindowHint() : ''
}

const currentRunningStep = computed(() => {
  return steps.value.find((s) => stepStates.value[s.key] === 'running')
})

async function showProgress(taskId: string, dirName?: string | null): Promise<TaskState | null> {
  progressVisible.value = true
  taskFailed.value = false
  resultVideoVisible.value = false
  resultIsImage.value = false
  progressPct.value = 0

  let state: TaskState | null = null
  try {
    state = await api.getTask(taskId)
    if (state && state.task_type) appState.currentTaskType = state.task_type
    // v8.4：档位快照（历史任务可能为空串 → 徽标不显示，不臆造档位）
    if (state) {
      appState.currentTaskLane = (state as any).lane || ''
      appState.currentTaskLaneModel = (state as any).lane_model || ''
    }
  } catch {
    /* ignore */
  }

  resetSteps(appState.currentTaskType)

  // 标记已完成步骤
  if (state) {
    markCompletedStepsFromState(state)
    const step = (state.current_step || '').replace(/^step_/, '')
    const status = state.current_status || ''
    // "error" 是终态事件名而非环节名（老数据会这么落盘），不覆盖实时环节
    if (step && step !== 'error') liveFailedStep.value = step
    if (step && status === 'running') {
      markStep(step, 'running')
    }
  }

  // 优化路线图 0.8：dirName / taskId 均来自后端（目录名可含用户输入），
  // 而 progressMessage 最终由 v-html 渲染，必须先转义再拼接，否则构成 XSS
  const dirInfo = dirName ? `<br><span class="text-muted text-xs">${t('dir')}: <span class="font-mono">${escapeHtml(dirName)}</span></span>` : ''
  progressMessage.value = `<span class="text-accent animate-pulse">${t('taskStarting')}</span><br><span class="text-muted">${t('task_')}: ${escapeHtml(taskId)}</span>${dirInfo}`

  // 加载已有中间产物（任务运行中也可查看）
  appState.currentArtifactsTaskId = taskId
  loadArtifacts()
  return state
}

// 进度页挂载：加载任务 + 按状态决定轮询/结果/暂停审查
async function mountProgressPage(taskId: string, dirName?: string | null) {
  const state = await showProgress(taskId, dirName)
  if (!state) return state
  appState.currentTaskType = state.task_type || appState.currentTaskType
  appState.currentDirName = state.dir_name || dirName || taskId
  const st = state.status
  // 后台是否真有活跃 pipeline：false 且任务未完成 → 需要续传
  const hasActive = state.active === true
  if ((st === 'running' || st === 'queued') && hasActive) {
    setRunning(taskId)
    // 立即用后端实时进度消息（排队中/当前步骤），避免首次展示「任务启动中 + 0%」占位
    if (state.current_message) {
      setProgressMessageHtml(
        `<span class="text-accent animate-pulse">${escapeHtml(state.current_message)}</span>`,
      )
    }
    startPolling(taskId)
  } else if (st === 'completed') {
    if (state.final_video_file) showResult(state.final_video_file, taskId, state.task_type)
    // 覆盖 showProgress 里的「任务启动中」占位：已完成任务不该显示启动中
    setProgressMessageHtml(t('taskComplete'))
    clearRetryCount(taskId)
    retryCount.value = 0
    clearRunning()
  } else if (st === 'failed') {
    taskFailed.value = true
    applyFailedMessage(state)
    retryCount.value = getRetryCount(taskId)
    clearRunning()
  } else if (st === 'pending' && state.current_status === 'awaiting_user') {
    // 暂停等待用户操作：释放并发槽位，不轮询
    const cp = (state as any).manual_config?.current_checkpoint || ''
    if (cp) awaitingCheckpoint.value = cp
    appState.isTaskRunning = false
  } else if (!hasActive) {
    // 未完成但后台无活跃 pipeline（服务重启后遗留 / 创建后未启动）：
    // 标记「待续传」，不轮询，提示用户点击续传恢复执行
    needsResume.value = true
    appState.isTaskRunning = false
    setProgressMessageHtml(
      `<span class="text-amber-400">${t('taskNotRunning')}</span><br><span class="text-muted text-xs">${t('taskNotRunningHint')}</span>`,
    )
  }
  return state
}

// 续传：调用后端 resume，恢复执行并立即进入轮询
async function resumeTask(taskId: string) {
  try {
    const d = await api.resumeTask(taskId)
    if (!d.ok) {
      showToast(t('failResume') + (d.detail ? ': ' + d.detail : ''), 3500)
      return
    }
    needsResume.value = false
    taskFailed.value = false
    setRunning(taskId)
    setProgressMessageHtml(`<span class="text-accent animate-pulse">${t('resuming')}</span>`)
    startPolling(taskId)
  } catch (e: any) {
    showToast(t('failResume') + (e.message ? ': ' + e.message : ''), 3500)
  }
}

// v6.1 问题反馈：失败任务重试（复用 resume 断点续传；被接受后重试计数 +1，
// 计数驱动失败面板「先重试、后上报」的渐进引导）
async function retryFailedTask(taskId: string) {
  try {
    const d = await api.resumeTask(taskId)
    if (!d.ok) {
      showToast(t('failResume') + (d.detail ? ': ' + d.detail : ''), 3500)
      return
    }
    retryCount.value = bumpRetryCount(taskId)
    needsResume.value = false
    taskFailed.value = false
    setRunning(taskId)
    setProgressMessageHtml(`<span class="text-accent animate-pulse">${t('resuming')}</span>`)
    startPolling(taskId)
  } catch (e: any) {
    showToast(t('failResume') + (e.message ? ': ' + e.message : ''), 3500)
  }
}

// 进度页卸载：停止一切轮询与临时状态
function unmountProgressPage() {
  stopPolling()
  appState.isTaskRunning = false
  appState.currentTaskId = null
  appState.currentArtifactsTaskId = null
  awaitingCheckpoint.value = ''
  needsResume.value = false
  taskFailed.value = false
  retryCount.value = 0
  liveFailedStep.value = ''
  fastRetry.value = null
  longTask.value = null
}

// v7.7 快速重试模式：开启 / 关闭（参数范围与「是否已可开启」由后端校验）
// v8.0：remember=true = 「以后自动」——后端同时写入设置页的全局 auto + 参数
async function setFastRetryMode(
  enabled: boolean,
  perMinute?: number,
  minutes?: number,
  remember = false,
  intervalMinutes?: number,
) {
  const taskId = appState.currentTaskId
  if (!taskId) return
  try {
    const d = await api.setFastRetry(taskId, {
      enabled, perMinute, minutes, remember, intervalMinutes,
    })
    if (d?.detail) {
      showToast(t('fastRetry.failed') + ': ' + d.detail, 4000)
      return
    }
    if (d?.fast_retry) fastRetry.value = d.fast_retry
    // 「以后自动」生效后同步设置页状态（避免下次打开设置页仍显示关闭）
    if (d?.fast_retry_settings) appState.fastRetrySettings = d.fast_retry_settings
    // 立即刷新一次，避免等 30s 轮询才看到「已开启 / 已关闭」
    await pollTaskProgress(taskId)
    // 开关切换后重排轮询：开启 → 1s 实时；关闭/到期 → 回到 30s
    reschedulePolling(taskId)
  } catch (e: any) {
    showToast(t('fastRetry.failed') + (e.message ? ': ' + e.message : ''), 3500)
  }
}

// v8.3 长任务模式：开启 / 关闭（保持现有重试频率，只延长总等待预算）
async function setLongTaskMode(enabled: boolean, timeoutMinutes?: number) {
  const taskId = appState.currentTaskId
  if (!taskId) return
  try {
    const d = await api.setLongTask(taskId, { enabled, timeoutMinutes })
    if (d?.detail) {
      showToast(t('longTask.failed') + ': ' + d.detail, 4000)
      return
    }
    if (d?.long_task) longTask.value = d.long_task
    // 立即刷新一次，避免等 30s 轮询才看到开关状态
    await pollTaskProgress(taskId)
  } catch (e: any) {
    showToast(t('longTask.failed') + (e.message ? ': ' + e.message : ''), 3500)
  }
}

async function pollTaskProgress(taskId: string) {
  if (!appState.isTaskRunning || !taskId) return
  // 1.7：in-flight 守卫，避免慢请求下轮询请求堆积、响应乱序覆盖进度
  if (pollInFlight) return
  pollInFlight = true
  try {
    const state = await api.getTask(taskId)
    consecutivePollFailures = 0
    connectionLost.value = false
    reportUpstreamErrors(state)

    progressPct.value = Math.round((state.current_progress || 0) * 100)
    // v7.7：快速重试状态（available 出现开关、enabled 显示进行中、finished_reason 提示收尾）
    fastRetry.value = (state as any).fast_retry || null
    // v8.3：长任务模式状态（开关 / 累计等待 / 到期原因）
    longTask.value = (state as any).long_task || null
    if (state.current_message) {
      // 0.8：后端消息最终由 v-html 渲染，必须转义
      // v7.0：有结构化 key 时用前端 22 语言文案渲染（后端只有 zh/en 兜底句）
      progressMessage.value = escapeHtml(
        renderBackendMessage(state),
      )
    }

    markCompletedStepsFromState(state)

    const step = (state.current_step || '').replace(/^step_/, '')
    const status = state.current_status || ''
    // "error" 是终态事件名而非环节名（老数据会这么落盘），不覆盖实时环节
    if (step && step !== 'error') liveFailedStep.value = step
    if (step && status === 'running') {
      markStep(step, 'running')
    }

    // 步骤 running 或完成时刷新产物列表（running 期间产物逐步生成）
    if (step) {
      scheduleArtifactRefresh()
    }

    if (state.status === 'completed') {
      // 成功口径：taskId 级持久化去重（进度页与任务列表轮询共享），
      // 避免用户离开页面 / 一键创作回列表后漏报成功
      trackTaskCompletedOnce(taskId, {
        task_type: state.task_type || appState.currentTaskType,
        // simple 任务携带生成模式（t2v / i2v / ti2vid / keyframes），便于 GA 按模式统计生成量
        ...(state.mode ? { mode: state.mode } : {}),
        source: 'progress',
      })
      showResult(state.final_video_file, taskId, state.task_type)
      // v8.3.0：任意类型任务成功出片后自增，InfistarIntroModal 据此弹一次介绍
      appState.taskSuccessTick += 1
      progressMessage.value = t('taskComplete')
      clearRetryCount(taskId)
      retryCount.value = 0
      clearRunning()
      scheduleArtifactRefresh()
    }

    if (state.status === 'failed' || (step === 'error' && status === 'failed')) {
      // 从失败消息中提取 HTTP 状态码（后端失败消息通常含 "HTTP 503"），便于 GA 按
      // status_code 维度统计失败原因趋势；提取不到则不带该参数
      const scMatch = (state.current_message || '').match(/HTTP (\d{3})/)
      trackTaskResultOnce('task_failed', taskId, {
        task_type: state.task_type || appState.currentTaskType,
        ...(state.mode ? { mode: state.mode } : {}),
        ...(scMatch ? { status_code: scMatch[1] } : {}),
        error: (state.current_message || '').slice(0, 120),
      })
      clearRunning()
      taskFailed.value = true
      applyFailedMessage(state)
      retryCount.value = getRetryCount(taskId)
    }

    // v6.0 手动模式：检测暂停等待（PENDING + current_checkpoint）
    const mc = (state as any).manual_config
    const cp = mc?.current_checkpoint || ''
    if (state.status === 'pending' && state.current_status === 'awaiting_user' && cp) {
      awaitingCheckpoint.value = cp
      // 暂停时不视为运行中（释放并发槽位后前端也停止轮询视为等待）
      appState.isTaskRunning = false
      scheduleArtifactRefresh()
    } else if (awaitingCheckpoint.value && (state.status === 'running' || state.status === 'queued')) {
      // 已恢复执行（含排队阶段）：立即清除暂停 UI，避免「继续」按钮残留可点
      awaitingCheckpoint.value = ''
    }
  } catch {
    // 1.7：连续失败 N 次 → 提示连接异常（此前无限静默轮询，用户看不到原因）
    consecutivePollFailures += 1
    if (consecutivePollFailures >= MAX_CONSECUTIVE_POLL_FAILURES) {
      connectionLost.value = true
    }
  } finally {
    pollInFlight = false
  }
}

function schedulePoll(taskId: string, gen: number) {
  if (gen !== pollGeneration) return
  // 快速模式 1s（已重试次数实时跳动），常规 30s。
  // 开关一出现（available）就用 1s：否则开启瞬间可能仍排在 30s 的回调里，
  // 面板上的次数要等半分钟才动一次。
  const hot = !!(fastRetry.value?.enabled || fastRetry.value?.available)
  const delay = hot ? FAST_POLL_INTERVAL : POLL_INTERVAL
  pollTimer = setTimeout(async () => {
    if (gen !== pollGeneration) return
    await pollTaskProgress(taskId)
    schedulePoll(taskId, gen)
  }, delay)
}

function startPolling(taskId: string) {
  stopPolling()
  const gen = pollGeneration
  // 立即执行首次轮询：恢复/继续后无需等一个完整轮询周期（30s）即可刷新状态
  void pollTaskProgress(taskId)
  schedulePoll(taskId, gen)
  // 1.7：后台标签页暂停轮询，恢复可见时立即补一次（省资源 + 状态不落后）
  document.addEventListener('visibilitychange', handlePollVisibility)
}

// 快速模式开关切换后重排下一次轮询（不额外立即请求）
function reschedulePolling(taskId: string) {
  if (!appState.isTaskRunning || appState.currentTaskId !== taskId) return
  pollGeneration += 1
  if (pollTimer) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
  schedulePoll(taskId, pollGeneration)
}

function stopPolling() {
  pollGeneration += 1
  if (pollTimer) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
  document.removeEventListener('visibilitychange', handlePollVisibility)
  connectionLost.value = false
}

function handlePollVisibility() {
  if (document.hidden) {
    if (pollTimer) {
      clearTimeout(pollTimer)
      pollTimer = null
    }
  } else if (appState.currentTaskId) {
    // 恢复可见：立即补一次轮询并恢复定时器
    void pollTaskProgress(appState.currentTaskId)
    startPolling(appState.currentTaskId)
  }
}

function showResult(videoPath?: string, taskId?: string | null, taskType?: string) {
  if (videoPath && taskId) {
    const isImage = (taskType || appState.currentTaskType) === 'image'
    resultIsImage.value = isImage
    resultVideoVisible.value = true
    resultVideoSrc.value = (isImage ? '/api/image/' : '/api/video/') + taskId
    // 完成即 100%：图片任务后端从不写 current_progress，进度条否则停在上一次的 0%
    progressPct.value = 100
  }
}

function setRunning(taskId: string) {
  appState.isTaskRunning = true
  appState.currentTaskId = taskId
  // 进入运行态即代表暂停结束：乐观清除暂停审查 UI，避免「继续」按钮残留
  awaitingCheckpoint.value = ''
}

function clearRunning() {
  appState.isTaskRunning = false
  appState.currentTaskId = null
  stopPolling()
}

export function useProgress() {
  return {
    progressVisible,
    progressPct,
    progressMessage,
    resultVideoVisible,
    resultVideoSrc,
    resultIsImage,
    steps,
    stepStates,
    taskFailed,
    failedMessage,
    retryWindowHint,
    liveFailedStep,
    awaitingCheckpoint,
    needsResume,
    retryCount,
    connectionLost,
    fastRetry,
    setFastRetryMode,
    longTask,
    setLongTaskMode,
    retryFailedTask,
    resumeTask,
    showProgress,
    mountProgressPage,
    unmountProgressPage,
    pollTaskProgress,
    startPolling,
    stopPolling,
    showResult,
    setRunning,
    clearRunning,
    markStep,
    markCompletedStepsFromState,
    resetSteps,
    setProgressMessageHtml,
  }
}
