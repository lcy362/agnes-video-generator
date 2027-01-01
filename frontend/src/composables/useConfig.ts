import { reactive, ref, computed } from 'vue'
import { appState } from '@/store'
import * as api from '@/api'
import { t, tf } from '@/i18n'
import { useToast } from './useToast'
import { useConfirm } from './useConfirm'
import { useGa } from './useGa'

const { showToast } = useToast()
const { confirmAsync } = useConfirm()
const { trackEvent } = useGa()

// ── API Key ──
const apiKeyStatus = ref<'none' | 'configured' | 'env'>('none')
// Key 状态是否已从后端取过一次：未取到之前不能拿 'none' 去拦提交（会误伤首屏）
const configLoaded = ref(false)
// 多 Key（v5.0 优化）：当前 Key 数 + 采集来源 + 去重后的 Key 列表（掩码 + 来源 + 稳定 id，无明文）
const keyCount = ref(0)
const keySource = ref('')
// domain: 该 Key 绑定的域名后缀（''=未绑定，回退全局域名）；persistable: 是否可持久化（仅 config 来源）
// auth_failed: 401 归因登记（后端 KeyRing 只记录事实，是否删除该 Key 由用户在前端决定）
type KeyAuthFailure = { count: number; status: number; domain: string; message: string; last_at: number }
const keyList = ref<{ id: string; mask: string; source: string; domain: string; persistable: boolean; enabled?: boolean; auth_failed?: KeyAuthFailure | null }[]>([])
const activeKeyCount = ref(0)

function isApiKeyConfigured() {
  return apiKeyStatus.value !== 'none'
}

async function saveApiKey(key: string) {
  const r = await api.saveApiKey(key)
  if (r.ok) {
    trackEvent('config_action', { action: 'save_api_key' })
    apiKeyStatus.value = 'configured'
    await loadKeyInfo()
  }
}

async function loadKeyInfo() {
  try {
    const d = await api.getConfigKeys()
    keyCount.value = d.key_count || 0
    activeKeyCount.value = d.active_count ?? d.key_count ?? 0
    keySource.value = d.source || ''
    keyList.value = d.keys || []
    // 同步 Key 状态：source 以 'env' 开头（env:1 / mixed:...）→ env；有 Key → configured
    if (keyCount.value > 0) {
      apiKeyStatus.value = keySource.value.startsWith('env') ? 'env' : 'configured'
    } else {
      apiKeyStatus.value = 'none'
    }
  } catch (e) {
    console.error('load /api/config/keys failed:', e)
  } finally {
    configLoaded.value = true
  }
}

// 保存单个 Key 绑定的域名（config 来源可持久化；env 来源前端不会调用）
async function setKeyEnabled(id: string, enabled: boolean) {
  const r = await api.setConfigKeyEnabled(id, enabled)
  if (r.ok) {
    trackEvent('config_action', { action: enabled ? 'enable_api_key' : 'disable_api_key' })
    showToast(enabled ? t('keyPoolOn') : t('keyPoolOff'), 2500)
    await loadKeyInfo()
    return true
  }
  showToast(r.detail || t('keyPoolSaveFailed'), 4500)
  return false
}

async function saveKeyDomain(id: string, domain: string) {
  const r = await api.saveConfigKeyDomain(id, domain)
  if (r.ok) {
    trackEvent('config_action', { action: 'save_key_domain', domain: domain || '(unset)' })
    showToast(t('keyDomainSaved'), 3000)
    keyList.value = (await api.getConfigKeys()).keys || []
    return true
  }
  showToast(r.detail || t('failSaveKeyDomain'), 4500)
  return false
}

// per-key 域名自动探测：逐 key 探测并补写 key -> domain 映射，返回结果供 UI 提示
const detectingKeys = ref(false)
let lastDetectAt = 0
async function detectKeyDomains(force = false): Promise<{ updated: number; failed: string[] } | null> {
  // 防抖：10 秒内不重复触发（避免频繁探测外部接口）
  if (detectingKeys.value || Date.now() - lastDetectAt < 10000) {
    showToast(t('detectKeysBusy'), 2500)
    return null
  }
  detectingKeys.value = true
  try {
    const d = await api.detectConfigKeyDomains(force)
    lastDetectAt = Date.now()
    showToast(t('detectKeysDone') + ': ' + (d.applied || 0), 3000)
    keyList.value = (await api.getConfigKeys()).keys || []
    const failed = (d.results || []).filter((x: any) => !x.ok).map((x: any) => x.mask)
    return { updated: d.applied || 0, failed }
  } catch (e: any) {
    showToast(e?.message || t('failDetectKeys'), 4500)
    return null
  } finally {
    detectingKeys.value = false
  }
}

async function removeKey(id: string) {
  if (!(await confirmAsync(t('removeKeyConfirm'), { action: 'remove_api_key' }))) return false
  const r = await api.removeConfigKey(id)
  if (r.ok) {
    trackEvent('config_action', { action: 'remove_api_key' })
    if (r.still_active) {
      showToast(t('keyStillActive') + ': ' + r.removed, 3500)
    } else {
      showToast(t('removedKey') + ': ' + r.removed, 3000)
    }
    keyCount.value = r.key_count || 0
    keySource.value = r.source || ''
    keyList.value = (await api.getConfigKeys()).keys || []
    if (keyCount.value > 0) {
      apiKeyStatus.value = keySource.value.startsWith('env') ? 'env' : 'configured'
    } else {
      apiKeyStatus.value = 'none'
    }
    return true
  }
  showToast(r.detail || t('failRemoveKey'), 4500)
  return false
}

async function saveMultiKeys(keysText: string) {
  const parts = keysText
    .split(/[\n,，;；\s]+/)
    .map((s) => s.trim())
    .filter(Boolean)
  if (parts.length === 0) return false
  // 已有 Key 时自动切换「追加」模式：新 Key 与现有 Key 合并，无需重输旧 Key
  const append = keyCount.value > 0
  const r = await api.saveConfigKeys(parts, append)
  if (r.ok) {
    trackEvent('config_action', { action: append ? 'add_api_key' : 'save_multi_api_keys', count: parts.length })
    keyCount.value = r.key_count || 0
    keySource.value = r.source || ''
    // source 以 'env' 开头（env:1 / mixed:...）→ env 优先；否则按 config 计
    if (keyCount.value > 0) {
      apiKeyStatus.value = keySource.value.startsWith('env') ? 'env' : 'configured'
    } else {
      apiKeyStatus.value = 'none'
    }
    return true
  }
  return false
}

async function clearApiKey() {
  if (apiKeyStatus.value === 'env') {
    showToast(t('clearEnvHint'), 3500)
    return
  }
  if (!(await confirmAsync(t('clearConfirm'), { action: 'clear_api_key' }))) return
  const r = await api.clearApiKey()
  if (r.ok) {
    trackEvent('config_action', { action: 'clear_api_key' })
    apiKeyStatus.value = 'none'
  } else {
    const d = await r.json().catch(() => ({}))
    showToast(d.detail || 'Failed to clear', 4500)
  }
}

// ── 模型 ──
const modelSyncStatus = ref<'idle' | 'syncing' | 'ok' | 'error'>('idle')
const modelSaveStatus = ref<'idle' | 'ok' | 'error'>('idle')
const modelErrorMsg = ref('')

// 付费档（Infistar）三个模型输入框的镜像值。设置页的「模型」下拉保存后要回填它们，
// 而 saveModels 在模块级，因此这几个 ref 与对齐函数都放模块级（与 appState 同为准单例）。
const laneModelText = ref('')
const laneModelImage = ref('')
const laneModelVideo = ref('')

/**
 * 主下拉保存成功后，把付费档三个输入框对齐到刚写入的模型。
 *
 * 后端已把 Infistar 的模型写进 ``infistar.models``（Agnes 槽保持不变），
 * 这里同步前端副本，避免「下拉显示 A、下方输入框仍是 B」。
 */
function syncInfistarModelFields() {
  const providers = appState.modelProviders
  const infModels = appState.lane.infistar.models
  if (providers.text === 'infistar' && appState.models.text) {
    laneModelText.value = appState.models.text
    infModels.text = appState.models.text
  }
  if (providers.image === 'infistar' && appState.models.image) {
    laneModelImage.value = appState.models.image
    infModels.image = appState.models.image
  }
  if (providers.video === 'infistar' && appState.models.video) {
    laneModelVideo.value = appState.models.video
    infModels.video = appState.models.video
  }
}

// 2.5-flash 已正式上线（无内测标记）；pro 系列（2.5-pro / 3.0-pro / *-alpha|beta|theta）
// 为付费模型，这里按「任意 agnes-<版本>-pro*」匹配，新增 pro 变体无需再改代码。
function isBetaModel(m: string): boolean {
  // 保留通用性：仍匹配任何带 "beta" 字样的模型（未来若有新 beta 模型）
  return typeof m === 'string' && /beta/i.test(m)
}

function isPaidModel(m: string): boolean {
  return (
    typeof m === 'string' &&
    (/agnes-[\d.]+-pro/.test(m) || m === 'agnes-video-2.5')
  )
}

// 灰度模型：官方已发布但仅向符合条件的账户逐步开放（如 agnes-3.1-flash），
// 未开通的账户调用会 404，下拉里标注「灰度中」提示。
function isGreyModel(m: string): boolean {
  return typeof m === 'string' && /^agnes-3\.1-flash$/i.test(m.trim())
}

const betaHintVisible = computed(() => {
  const val = (appState.models.text || '').replace(t('modelBetaTag'), '')
  return isBetaModel(val)
})

async function loadModels() {
  try {
    const r = await fetch('/api/models')
    if (r.ok) {
      const d = await r.json()
      if (d.models) appState.modelListCache = d.models
      if (d.video_capabilities) appState.videoCapabilities = d.video_capabilities
      // v8.1：图片侧能力（参考图上限，与视频侧同构）
      if (d.image_capabilities) appState.imageCapabilities = d.image_capabilities
      // v8.0：简单视频一键预设（后端单一来源）
      if (d.simple_default) appState.simpleDefault = d.simple_default
    }
  } catch (e) {
    console.error('load /api/models failed:', e)
  }
  try {
    const cd = await api.getConfig()
    const sel = cd.models || {}
    appState.models = {
      text: sel.text || '',
      image: sel.image || '',
      video: sel.video || '',
      text_provider: sel.text_provider || '',
    }
    if (sel.text_provider) appState.textProviderSelected = sel.text_provider
  } catch (e) {
    console.error('load model config failed:', e)
  }
}

async function syncModels() {
  modelSyncStatus.value = 'syncing'
  try {
    const r = await fetch('/api/models?refresh=1')
    if (r.ok) {
      const d = await r.json()
      if (d.models) appState.modelListCache = d.models
      if (d.video_capabilities) appState.videoCapabilities = d.video_capabilities
      if (d.image_capabilities) appState.imageCapabilities = d.image_capabilities
      if (d.simple_default) appState.simpleDefault = d.simple_default
      modelSyncStatus.value = 'ok'
      setTimeout(() => (modelSyncStatus.value = 'idle'), 1500)
    } else {
      modelSyncStatus.value = 'error'
      setTimeout(() => (modelSyncStatus.value = 'idle'), 1500)
    }
  } catch (e) {
    modelSyncStatus.value = 'error'
    setTimeout(() => (modelSyncStatus.value = 'idle'), 1500)
  }
}

async function saveModels() {
  if (!appState.models.text) {
    modelSaveStatus.value = 'error'
    modelErrorMsg.value = t('modelTextRequired')
    return
  }
  try {
    const r = await api.saveModels(appState.models)
    if (r.ok) {
      syncInfistarModelFields()
      trackEvent('config_action', { action: 'save_models', text_model: appState.models.text })
      modelSaveStatus.value = 'ok'
      setTimeout(() => (modelSaveStatus.value = 'idle'), 2000)
    } else {
      const d = await r.json().catch(() => ({}))
      modelErrorMsg.value = d.detail || t('modelSaveFailed')
      modelSaveStatus.value = 'error'
    }
  } catch (e) {
    modelErrorMsg.value = t('networkError')
    modelSaveStatus.value = 'error'
  }
}

// ── 文本模型供应商（v7.0 可插拔多供应商）──
// 表单态（display_name / api / base_url / api_key / 拉取候选模型）
const providerName = ref('')
const providerApi = ref('openai-completions')
const providerBaseUrl = ref('')
const providerApiKey = ref('')
// 拉取模型探测进行中（按钮禁用/文案）
const providerTestBusy = ref(false)
const providerSaveStatus = ref<'idle' | 'ok' | 'error'>('idle')
const providerErrorMsg = ref('')

// 回填供应商列表 + 当前所选 + 各供应商候选模型缓存
async function loadTextProviders() {
  try {
    const d = await api.fetchTextProviders()
    appState.textProviders = d.providers || []
    appState.textProviderSelected = d.selected || 'agnes'
    if (appState.models.text_provider) appState.textProviderSelected = appState.models.text_provider
    const cache: Record<string, string[]> = {}
    ;(appState.textProviders || []).forEach((p: any) => {
      if (Array.isArray(p.models)) cache[p.provider] = p.models
      else cache[p.provider] = []
    })
    appState.providerModelCache = cache
  } catch (e) {
    console.error('load /api/config/text-providers failed:', e)
  }
}

// 保存（落盘）供应商；成功后刷新列表
async function saveTextProvider(payload: {
  provider: string
  display_name: string
  api: string
  base_url: string
  api_key: string
  models_json: string
}): Promise<boolean> {
  providerSaveStatus.value = 'idle'
  try {
    const r = await api.saveTextProvider(payload)
    if (r && r.ok) {
      trackEvent('config_action', { action: 'save_text_provider', provider: payload.display_name })
      showToast(t('providerSaved'), 3000)
      providerSaveStatus.value = 'ok'
      setTimeout(() => (providerSaveStatus.value = 'idle'), 2000)
      await loadTextProviders()
      return true
    }
    providerErrorMsg.value = r?.detail || t('providerSaveFailed')
    providerSaveStatus.value = 'error'
    showToast(providerErrorMsg.value, 4500)
    return false
  } catch (e: any) {
    providerErrorMsg.value = e?.message || t('providerSaveFailed')
    providerSaveStatus.value = 'error'
    return false
  }
}

// 删除供应商；若删除的是当前所选则回退 agnes
async function deleteTextProvider(id: string): Promise<boolean> {
  if (!(await confirmAsync(t('providerDeleteConfirm'), { action: 'delete_text_provider' }))) return false
  try {
    const r = await api.deleteTextProvider(id)
    if (r && r.ok) {
      showToast(t('providerDeleted'), 3000)
      if (appState.textProviderSelected === id) {
        appState.textProviderSelected = 'agnes'
        appState.models.text_provider = ''
      }
      // 删除会影响其它供应商的模型下拉，刷新列表
      await loadTextProviders()
      return true
    }
    showToast(r?.detail || t('providerDeleteFailed'), 4500)
    return false
  } catch (e: any) {
    showToast(e?.message || t('providerDeleteFailed'), 4500)
    return false
  }
}

// 用用户此刻输入探测拉模型列表（不落盘），返回 models 供下拉预览
async function testTextProvider(payload: {
  base_url: string
  api_key: string
  api: string
  provider?: string
}): Promise<string[]> {
  providerTestBusy.value = true
  try {
    const d = await api.testTextProvider(payload)
    if (d && d.ok) {
      const list: string[] = d.models || []
      showToast(t('providerModelFetched') + ': ' + list.length, 3000)
      return list
    }
    showToast(d?.error || t('providerModelFetchFailed'), 4500)
    return []
  } catch (e: any) {
    showToast(e?.message || t('providerModelFetchFailed'), 4500)
    return []
  } finally {
    providerTestBusy.value = false
  }
}

// 将候选模型正式写入该供应商并落盘
async function syncTextProviderModels(providerId: string, models: string[]): Promise<boolean> {
  try {
    const r = await api.syncTextProviderModels(providerId, models)
    if (r && r.ok) {
      showToast(t('providerSaved'), 3000)
      await loadTextProviders()
      return true
    }
    showToast(r?.detail || t('providerSaveFailed'), 4500)
    return false
  } catch (e: any) {
    showToast(e?.message || t('providerSaveFailed'), 4500)
    return false
  }
}

// ── 域名 ──
const domainSaveStatus = ref<'idle' | 'ok' | 'error'>('idle')
const domainErrorMsg = ref('')

async function saveDomain() {
  const domain = appState.agnesDomain
  try {
    const r = await api.saveDomain(domain)
    if (r.ok) {
      trackEvent('config_action', { action: 'save_domain', domain })
      domainSaveStatus.value = 'ok'
      setTimeout(() => (domainSaveStatus.value = 'idle'), 2000)
      return true
    } else {
      const d = await r.json().catch(() => ({}))
      domainErrorMsg.value = d.detail || t('domainSaveFailed')
      domainSaveStatus.value = 'error'
      return false
    }
  } catch (e) {
    domainErrorMsg.value = t('networkError')
    domainSaveStatus.value = 'error'
    return false
  }
}

// ── 水印 ──
async function toggleWatermark(enabled: boolean) {
  const r = await api.setWatermark(enabled)
  if (r.ok) {
    trackEvent('config_action', { action: 'toggle_watermark', enabled: enabled ? 'on' : 'off' })
    appState.watermarkEnabled = enabled
    showToast(enabled ? t('watermarkEnabled') : t('watermarkDisabled'))
  }
}

// ── 快速重试全局设置（v8.0）──
// 开启后任何任务连续 2 次队列忙信号都会**自动**进入快速重试，不必再点进度页开关；
// 未开启时进度页仍保留手动开关（并可选「以后自动」）。
const fastRetryAuto = ref(false)
const fastRetryPerMinute = ref(30)
const fastRetryMinutes = ref(3)
// v8.4：两轮快速重试之间的常规节奏间隔 X（分钟）
const fastRetryIntervalMinutes = ref(5)
const fastRetrySaveStatus = ref<'idle' | 'ok' | 'error'>('idle')

function syncFastRetrySettings() {
  const s = appState.fastRetrySettings
  fastRetryAuto.value = !!s.auto
  fastRetryPerMinute.value = s.per_minute || 30
  fastRetryMinutes.value = s.minutes || 3
  fastRetryIntervalMinutes.value = s.interval_minutes || 5
}

async function saveFastRetrySettings(): Promise<boolean> {
  const x = Math.max(1, Math.min(120, Math.round(Number(fastRetryPerMinute.value) || 1)))
  const y = Math.max(1, Math.min(30, Math.round(Number(fastRetryMinutes.value) || 1)))
  const iv = Math.max(1, Math.min(60, Math.round(Number(fastRetryIntervalMinutes.value) || 5)))
  try {
    const r = await api.saveFastRetryConfig({
      auto: fastRetryAuto.value, perMinute: x, minutes: y, intervalMinutes: iv,
    })
    if (!r?.ok) {
      fastRetrySaveStatus.value = 'error'
      showToast(r?.detail || t('fastRetry.failed'), 4000)
      return false
    }
    const next = r.fast_retry || { auto: fastRetryAuto.value, per_minute: x, minutes: y }
    appState.fastRetrySettings = {
      auto: !!next.auto,
      per_minute: next.per_minute || x,
      minutes: next.minutes || y,
      interval_minutes: next.interval_minutes || iv,
    }
    syncFastRetrySettings()
    trackEvent('config_action', {
      action: 'save_fast_retry',
      auto: fastRetryAuto.value ? 'on' : 'off',
      per_minute: String(fastRetryPerMinute.value),
    })
    fastRetrySaveStatus.value = 'ok'
    setTimeout(() => (fastRetrySaveStatus.value = 'idle'), 2000)
    showToast(t('fastRetry.autoSaved'), 2500)
    return true
  } catch (e) {
    fastRetrySaveStatus.value = 'error'
    showToast(t('fastRetry.failed'), 4000)
    return false
  }
}

// ── 长任务模式全局默认（v8.3）──
// 开启后新建的视频任务自动带上长任务模式与默认超时；进度页只能开启、不提供关闭，
// 关闭统一走这里（与「快速重试 auto」的两层结构一致）。
const longTaskEnabled = ref(false)
const longTaskMinutes = ref(60)
const longTaskSaveStatus = ref<'idle' | 'ok' | 'error'>('idle')

function syncLongTaskSettings() {
  const s = appState.longTaskSettings
  longTaskEnabled.value = !!s.enabled
  longTaskMinutes.value = s.minutes || 60
}

async function saveLongTaskSettings(): Promise<boolean> {
  const y = Math.max(5, Math.min(480, Math.round(Number(longTaskMinutes.value) || 60)))
  try {
    const r = await api.saveLongTaskConfig({ enabled: longTaskEnabled.value, minutes: y })
    if (!r?.ok) {
      longTaskSaveStatus.value = 'error'
      showToast(r?.detail || t('longTask.failed'), 4000)
      return false
    }
    const next = r.long_task || { enabled: longTaskEnabled.value, minutes: y }
    appState.longTaskSettings = {
      enabled: !!next.enabled,
      minutes: next.minutes || y,
    }
    syncLongTaskSettings()
    trackEvent('config_action', {
      action: 'save_long_task',
      enabled: longTaskEnabled.value ? 'on' : 'off',
      minutes: String(longTaskMinutes.value),
    })
    longTaskSaveStatus.value = 'ok'
    setTimeout(() => (longTaskSaveStatus.value = 'idle'), 2000)
    showToast(t('longTask.saved'), 2500)
    return true
  } catch (e) {
    longTaskSaveStatus.value = 'error'
    showToast(t('longTask.failed'), 4000)
    return false
  }
}

// ── 工作区 ──
const isRegression = computed(() => appState.workingDirSource === 'regression')

function wsDisplayName(ws: any): string {
  if (ws && ws.is_default) return t('workspaceDefault')
  return (ws && (ws.name || ws.path)) || ''
}

async function renderWorkspaces() {
  try {
    const d = await api.getWorkspaces()
    const cfg = await api.getConfig()
    appState.workspaces = d.workspaces || []
    appState.activeWorkspace = d.active_workspace || ''
    appState.workingDirSource = cfg.working_dir_source || 'config'
  } catch (e) {
    console.error('renderWorkspaces error:', e)
  }
}

async function activateWorkspace(path: string) {
  const r = await api.activateWorkspace(path)
  if (r.ok) {
    await renderWorkspaces()
  } else {
    const d = await r.json().catch(() => ({}))
    showToast(d.detail || t('failSwitchMode'), 4500)
  }
}

async function removeWorkspaceEntry(path: string) {
  if (!(await confirmAsync(t('workspaceRemoveConfirm'), { action: 'workspace_remove' }))) return
  const r = await api.removeWorkspace(path)
  if (r.ok) {
    await renderWorkspaces()
  } else {
    const d = await r.json().catch(() => ({}))
    showToast(d.detail || t('failSwitchMode'), 4500)
  }
}

async function browseDirectory(): Promise<string | null> {
  try {
    const d = await api.pickDirectory()
    if (d.ok && d.path) return d.path
  } catch (e) {
    showToast(t('networkError'), 3500)
  }
  return null
}

async function addWorkspace(path: string, name: string) {
  if (!path) return
  const r = await api.addWorkspace(path, name)
  if (r.ok) {
    await renderWorkspaces()
  } else {
    const d = await r.json().catch(() => ({}))
    showToast(d.detail || t('failSwitchMode'), 4500)
  }
}

export function useConfig() {

// ── v8.4：模型档位（Agnes 免费档 / Infistar 付费档）──────────────────────
//
// 口径：Infistar 是**第三方付费服务**（需自备 Key、按量计费），Agnes 是基础
// 免费档；切档不改任务流程、不影响免费档可用性。付费档必须**先测试连通再允许
// 切换**，避免出现「切过去了但每个请求都 401」的半坏状态。
const laneActive = computed(() => appState.lane.active)
const laneInfistarConfigured = computed(() => appState.lane.infistar.configured)
const laneSwitching = ref(false)
const laneTestBusy = ref(false)
const laneTestResult = ref<{ ok: boolean; text: string } | null>(null)
// 付费档表单（草稿态；保存后才落盘，掩码 Key 不回填明文）
const laneBaseUrl = ref(appState.lane.infistar.base_url || 'https://infistar.ai/v1')
const laneApiKey = ref('')

function syncLaneState(payload: any) {
  if (!payload) return
  // v8.5：三类各自的供应商选择
  if (payload.providers) {
    appState.modelProviders = { text: 'agnes', image: 'agnes', video: 'agnes', ...payload.providers }
  }
  const inf = payload.infistar || {}
  appState.lane.active = (payload.active || 'agnes') as 'agnes' | 'infistar'
  appState.lane.agnesConfigured = !!payload.agnes?.configured
  appState.lane.infistar = {
    configured: !!inf.configured,
    base_url: inf.base_url || 'https://infistar.ai/v1',
    base_url_options: inf.base_url_options || ['https://infistar.ai/v1', 'https://infistar.cc/v1'],
    api_key: inf.api_key || '',
    models: { ...(inf.models || { text: '', image: '', video: '' }) },
    presets: { ...(inf.presets || { text: [], image: [], video: [] }) },
  }
  laneBaseUrl.value = appState.lane.infistar.base_url
  laneModelText.value = appState.lane.infistar.models.text || ''
  laneModelImage.value = appState.lane.infistar.models.image || ''
  laneModelVideo.value = appState.lane.infistar.models.video || ''
}

async function loadLane() {
  try {
    syncLaneState(await api.getLane())
  } catch (e) {
    console.error('load /api/lane failed:', e)
  }
}

/** 切档：付费档要求已配置 Key；失败给出可读原因，不静默失败。 */
async function switchLane(lane: 'agnes' | 'infistar') {
  if (lane === appState.lane.active) return true
  if (lane === 'infistar' && !appState.lane.infistar.configured) {
    showToast(t('laneNeedKey'), 4000)
    return false
  }
  laneSwitching.value = true
  try {
    const r = await api.activateLane(lane)
    if (r.ok) {
      syncLaneState(r)
      trackEvent('config_action', { action: 'switch_lane', lane })
      showToast(lane === 'infistar' ? t('laneSwitchedPaid') : t('laneSwitchedFree'), 3000)
      // 两档模型目录完全不同，切完重新拉一次，避免下拉残留另一档的模型
      void syncModels()
      return true
    }
    showToast(r.detail || t('laneSwitchFailed'), 4500)
    return false
  } finally {
    laneSwitching.value = false
  }
}

/** 设置某一类型使用的供应商（两步配置的第一步）。 */
async function setKindProvider(kind: 'text' | 'image' | 'video', provider: string) {
  try {
    const r = await api.setModelProvider(kind, provider)
    if (r.ok) {
      syncLaneState(r)
      trackEvent('config_action', { action: 'set_provider', kind, provider })
      // 供应商变了 → 该类型的模型目录整体换掉，重新拉一次
      await syncModels()
      return true
    }
    showToast(r.detail || t('providerSwitchFailed'), 4500)
    return false
  } catch (e: any) {
    showToast(e?.message || t('providerSwitchFailed'), 4500)
    return false
  }
}

/** 一键把三类模型全部切回 Agnes 免费档。 */
async function resetAllToFree() {
  try {
    const r = await api.resetToFree()
    if (r.ok) {
      syncLaneState(r)
      trackEvent('config_action', { action: 'reset_all_free' })
      showToast(t('resetFreeDone'), 3500)
      // 必须等目录拉回来再落模型 ID，否则下拉短暂为空、输入框被清空
      await syncModels()
      if (r.models) appState.models = { ...appState.models, ...r.models }
      return true
    }
    showToast(r.detail || t('resetFreeFailed'), 4500)
    return false
  } catch (e: any) {
    showToast(e?.message || t('resetFreeFailed'), 4500)
    return false
  }
}

/** 只读连通性探测：GET /v1/models，不产生生成费用。 */
async function testLaneInfistar() {
  if (!laneApiKey.value.trim() && !appState.lane.infistar.configured) {
    showToast(t('laneNeedKey'), 3500)
    return false
  }
  laneTestBusy.value = true
  laneTestResult.value = null
  try {
    const r = await api.testInfistarLane({
      base_url: laneBaseUrl.value,
      api_key: laneApiKey.value.trim(),
    })
    if (r.ok) {
      const text = tf('laneTestOk', { count: r.model_count || 0 })
      laneTestResult.value = { ok: true, text }
      showToast(text, 3500)
      return true
    }
    const detail = r.detail ? `（${r.detail}）` : ''
    laneTestResult.value = { ok: false, text: `${t('laneTestFail')}${detail}` }
    showToast(laneTestResult.value.text, 5000)
    return false
  } finally {
    laneTestBusy.value = false
  }
}

/** 保存付费档配置；保存成功即视为已接入（可切档）。 */
async function saveLaneInfistar() {
  if (!laneApiKey.value.trim() && !appState.lane.infistar.configured) {
    showToast(t('laneNeedKey'), 3500)
    return false
  }
  try {
    const r = await api.saveInfistarLane({
      base_url: laneBaseUrl.value,
      api_key: laneApiKey.value.trim(),
      text: laneModelText.value.trim(),
      image: laneModelImage.value.trim(),
      video: laneModelVideo.value.trim(),
    })
    if (r.ok) {
      laneApiKey.value = ''
      syncLaneState(r)
      trackEvent('config_action', { action: 'save_infistar_lane' })
      showToast(t('laneSaveOk'), 3500)
      return true
    }
    showToast(r.detail || t('laneSaveFail'), 4500)
    return false
  } catch (e: any) {
    showToast(e?.message || t('laneSaveFail'), 4500)
    return false
  }
}

  return {
    apiKeyStatus,
    configLoaded,
    keyCount,
    activeKeyCount,
    keySource,
    keyList,
    setKeyEnabled,
    isApiKeyConfigured,
    saveApiKey,
    saveMultiKeys,
    loadKeyInfo,
    removeKey,
    saveKeyDomain,
    detectKeyDomains,
    detectingKeys,
    clearApiKey,
    laneActive,
    laneInfistarConfigured,
    laneSwitching,
    laneTestBusy,
    laneTestResult,
    laneBaseUrl,
    laneApiKey,
    laneModelText,
    laneModelImage,
    laneModelVideo,
    loadLane,
    switchLane,
    setKindProvider,
    resetAllToFree,
    testLaneInfistar,
    saveLaneInfistar,
    modelSyncStatus,
    modelSaveStatus,
    modelErrorMsg,
    betaHintVisible,
    isBetaModel,
    isPaidModel,
    isGreyModel,
    loadModels,
    syncModels,
    saveModels,
    providerName,
    providerApi,
    providerBaseUrl,
    providerApiKey,
    providerTestBusy,
    providerSaveStatus,
    providerErrorMsg,
    loadTextProviders,
    saveTextProvider,
    deleteTextProvider,
    testTextProvider,
    syncTextProviderModels,
    domainSaveStatus,
    domainErrorMsg,
    saveDomain,
    toggleWatermark,
    fastRetryAuto,
    fastRetryPerMinute,
    fastRetryMinutes,
    fastRetryIntervalMinutes,
    fastRetrySaveStatus,
    syncFastRetrySettings,
    saveFastRetrySettings,
    longTaskEnabled,
    longTaskMinutes,
    longTaskSaveStatus,
    syncLongTaskSettings,
    saveLongTaskSettings,
    isRegression,
    wsDisplayName,
    renderWorkspaces,
    activateWorkspace,
    removeWorkspaceEntry,
    browseDirectory,
    addWorkspace,
  }
}
