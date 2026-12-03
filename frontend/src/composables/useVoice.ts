import { ref, reactive, computed } from 'vue'
import { appState } from '@/store'
import * as api from '@/api'
import { t, currentLang } from '@/i18n'
import { useToast } from './useToast'
import { useConfirm } from './useConfirm'
import type { Voice } from '@/types'

const { showToast } = useToast()
const { confirmAsync } = useConfirm()

// 4 个任务的音色选择（c/m/a/p）
export const voiceSelections = reactive<Record<string, string>>({
  c: 'zh-CN-XiaoxiaoNeural',
  m: 'zh-CN-XiaoxiaoNeural',
  a: 'zh-CN-XiaoxiaoNeural',
  p: 'zh-CN-XiaoxiaoNeural',
})

// picker 弹窗状态
const pickerVisible = ref(false)
const pickerTask = ref<string | null>(null)
const activeLang = ref('zh')
const query = ref('')
const selectedId = ref<string | null>(null)

let vpAudio: HTMLAudioElement | null = null
let vpAudioUrl: string | null = null
const playingId = ref<string | null>(null)

const voiceIndex = computed(() => appState.voiceIndex)

async function initVoiceSelector() {
  try {
    const catalog = await api.getVoices()
    appState.voiceCatalog = catalog
    catalog.languages.forEach((g: any) =>
      g.voices.forEach((v: Voice) => {
        appState.voiceIndex[v.id] = v
      }),
    )
    ensureCompatibleDefaults()
  } catch (e) {
    console.error('load voices failed:', e)
    appState.voiceCatalog = { languages: [], compat_hint: {} }
  }
}

function voiceDesc(v: Voice): string {
  if (!v) return ''
  return `${v.region} · ${v.gender === 'female' ? t('voiceGenderFemale') : t('voiceGenderMale')}`
}

function voiceName(task: string): string {
  const id = voiceSelections[task]
  const v = voiceIndex.value[id]
  if (v) return v.name
  return id ? id.split('-').pop()!.replace('Neural', '') : ''
}

function voiceDescription(task: string): string {
  const id = voiceSelections[task]
  const v = voiceIndex.value[id]
  return v ? voiceDesc(v) : ''
}

function openVoicePicker(task: string) {
  pickerTask.value = task
  activeLang.value = currentLang.value
  query.value = ''
  selectedId.value = voiceSelections[task] || null
  pickerVisible.value = true
  document.body.style.overflow = 'hidden'
}

function closeVoicePicker() {
  stopVoicePreview()
  pickerVisible.value = false
  document.body.style.overflow = ''
}

const activeGroup = computed(() => {
  const catalog = appState.voiceCatalog
  if (!catalog) return null
  return catalog.languages.find((g) => g.code === activeLang.value) || null
})

const filteredVoices = computed(() => {
  const group = activeGroup.value
  if (!group) return []
  const q = query.value.trim().toLowerCase()
  let voices = group.voices || []
  if (q) {
    voices = voices.filter((v) => {
      const hay = [v.name, v.local_name, v.region, (v.style_tags || []).join(' '), v.region_code, v.id]
        .join(' ')
        .toLowerCase()
      return hay.includes(q)
    })
  }
  return voices
})

// ═══════════════════════════════════════════════════
// 音色 × 语言兼容性（提交时 audio_lang = 当前界面语言）
// ═══════════════════════════════════════════════════
// 后端 core/audio/voices.py::LANG_COMPAT 经 /api/voices 的 compat_hint 下发，
// 前端复用同一张表：不兼容的音色在选择器里直接禁用，避免"选完 → 提交 → 422"
// 这一整轮摩擦（GA 实测该类报错占提交失败的 14%）。
const MANUAL_TASKS = new Set<string>()

/** 音色所属的项目语言码（fil → tl，与后端归一保持一致）。 */
function voiceLang(v: Voice | null | undefined): string {
  if (!v) return ''
  if (v.lang) return v.lang
  const prefix = (v.id || '').split('-')[0].toLowerCase()
  return prefix === 'fil' ? 'tl' : prefix
}

/**
 * 该音色能否朗读 target 语言（默认取当前界面语言）。
 *
 * 表里查不到的语言组按"只能读自己"处理，与后端 ``is_voice_compatible`` 一致。
 */
function isVoiceCompatible(
  v: Voice | null | undefined,
  target: string = currentLang.value,
): boolean {
  const vl = voiceLang(v)
  if (!vl) return true
  const supported = (appState.voiceCatalog?.compat_hint || {})[vl] || [vl]
  return supported.includes(target)
}

/** 当前界面语言在音色目录里的显示名（提示文案用）。 */
const targetLangLabel = computed(() => {
  const code = currentLang.value
  const group = appState.voiceCatalog?.languages.find((g) => g.code === code)
  return group ? group.label : code
})

/** 当前分组内是否所有音色都不支持当前界面语言（用于顶部提示条）。 */
const activeGroupAllIncompatible = computed(() => {
  const list = activeGroup.value?.voices || []
  return list.length > 0 && list.every((v) => !isVoiceCompatible(v))
})

/**
 * 把「用户从未手动选过」的音色纠正为当前界面语言可用的默认音色。
 *
 * 默认值硬编码为 zh-CN-XiaoxiaoNeural，在 ru / ar / th / hi 等界面下不可用，
 * 提交必然失败。用户显式选过的（MANUAL_TASKS）不覆盖。
 */
function ensureCompatibleDefaults() {
  const groups = appState.voiceCatalog?.languages || []
  const pool = groups.flatMap((g) => g.voices || [])
  if (!pool.length) return
  // 优先本语言组，其次任意兼容音色
  const fallback =
    pool.find((v) => voiceLang(v) === currentLang.value && isVoiceCompatible(v)) ||
    pool.find((v) => isVoiceCompatible(v))
  if (!fallback) return
  for (const task of Object.keys(voiceSelections)) {
    if (MANUAL_TASKS.has(task)) continue
    const cur = appState.voiceIndex[voiceSelections[task]]
    if (cur && isVoiceCompatible(cur)) continue
    voiceSelections[task] = fallback.id
  }
}

function selectVoice(id: string) {
  selectedId.value = id
}

function updateCurrentSelection() {
  // 由组件读取 selectedId
}

function onVoiceSearch(value: string) {
  query.value = value
}

async function previewVoice(id: string) {
  if (playingId.value === id) {
    stopVoicePreview()
    return
  }
  stopVoicePreview()
  const v = voiceIndex.value[id]
  const text = v ? v.preview_text : ''
  const url = `/api/voices/preview?voice=${encodeURIComponent(id)}&text=${encodeURIComponent(text)}`
  playingId.value = id
  try {
    const r = await fetch(url)
    if (!r.ok) throw new Error('preview failed')
    const blob = await r.blob()
    vpAudioUrl = URL.createObjectURL(blob)
    vpAudio = new Audio(vpAudioUrl)
    vpAudio.onended = () => {
      playingId.value = null
      vpAudio = null
      if (vpAudioUrl) {
        URL.revokeObjectURL(vpAudioUrl)
        vpAudioUrl = null
      }
    }
    await vpAudio.play()
  } catch (err) {
    console.error('voice preview error:', err)
    playingId.value = null
    if (vpAudioUrl) {
      URL.revokeObjectURL(vpAudioUrl)
      vpAudioUrl = null
    }
    showToast(t('previewFailed'), 3000)
  }
}

function stopVoicePreview() {
  if (vpAudio) {
    vpAudio.pause()
    vpAudio = null
  }
  if (vpAudioUrl) {
    URL.revokeObjectURL(vpAudioUrl)
    vpAudioUrl = null
  }
  playingId.value = null
}

async function confirmVoiceSelection() {
  if (!pickerTask.value || !selectedId.value) {
    closeVoicePicker()
    return
  }
  const v = voiceIndex.value[selectedId.value]
  if (!isVoiceCompatible(v)) {
    const ok = await confirmAsync(t('voiceCompatWarning'), { action: 'confirm_voice_compat' })
    if (!ok) return
  }
  MANUAL_TASKS.add(pickerTask.value)
  voiceSelections[pickerTask.value] = selectedId.value
  closeVoicePicker()
}

export function useVoice() {
  return {
    voiceSelections,
    pickerVisible,
    pickerTask,
    activeLang,
    query,
    selectedId,
    playingId,
    voiceIndex,
    activeGroup,
    filteredVoices,
    voiceName,
    voiceDescription,
    voiceLang,
    isVoiceCompatible,
    targetLangLabel,
    activeGroupAllIncompatible,
    ensureCompatibleDefaults,
    initVoiceSelector,
    openVoicePicker,
    closeVoicePicker,
    selectVoice,
    onVoiceSearch,
    previewVoice,
    stopVoicePreview,
    confirmVoiceSelection,
  }
}
