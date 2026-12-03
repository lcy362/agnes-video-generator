<script setup lang="ts">
import { watch } from 'vue'
import { t, currentLang } from '@/i18n'
import { useVoice } from '@/composables/useVoice'

const props = defineProps<{
  task: string // c/m/a/p
}>()

const { voiceName, voiceDescription, openVoicePicker, ensureCompatibleDefaults } = useVoice()

// 配音语言 = 界面语言；切语言后把「用户没手动选过」的音色纠正回来，
// 否则默认的 zh 音色在 ru / ar / th 等界面下必然提交失败。
watch(currentLang, () => ensureCompatibleDefaults())
</script>

<template>
  <div
    class="voice-selector"
    role="button"
    tabindex="0"
    data-track="open_voice_picker"
    :data-track-params="JSON.stringify({ task: props.task })"
    @click="openVoicePicker(props.task)"
    @keydown.enter.prevent="openVoicePicker(props.task)"
    @keydown.space.prevent="openVoicePicker(props.task)"
  >
    <span class="vs-main">
      <span class="vs-name">{{ voiceName(props.task) }}</span>
      <span class="vs-desc">{{ voiceDescription(props.task) || t('voiceDefaultDesc') }}</span>
    </span>
    <span class="vs-arrow">▾</span>
  </div>
</template>
