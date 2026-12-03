<script setup lang="ts">
import { computed } from 'vue'
import { t, tf } from '@/i18n'
import { useVoice } from '@/composables/useVoice'
import { useModalA11y } from '@/composables/useModalA11y'
import { useToast } from '@/composables/useToast'
import { appState } from '@/store'
import type { Voice } from '@/types'

const {
  pickerVisible,
  activeLang,
  query,
  selectedId,
  playingId,
  activeGroup,
  filteredVoices,
  targetLangLabel,
  activeGroupAllIncompatible,
  isVoiceCompatible,
  closeVoicePicker,
  selectVoice,
  onVoiceSearch,
  previewVoice,
  confirmVoiceSelection,
} = useVoice()

const { showToast } = useToast()

// 3.4：ESC + focus trap + 焦点还原
const { containerRef } = useModalA11y(pickerVisible, closeVoicePicker)

const selectedVoiceName = computed(() => {
  const v = appState.voiceIndex[selectedId.value as string]
  return v ? `${v.name}（${v.region}）` : (selectedId.value || '—')
})

// 不兼容的音色不落选：提前拦下，而不是选完提交后由后端 422 打回
function pickVoice(v: Voice) {
  if (!isVoiceCompatible(v)) {
    showToast(tf('voiceIncompatibleHint', { lang: targetLangLabel.value }), 3200)
    return
  }
  selectVoice(v.id)
}
</script>

<template>
  <div v-if="pickerVisible" ref="containerRef" class="vp-overlay" data-track="close_voice_picker" data-track-params='{"via":"overlay"}' @click.self="closeVoicePicker">
    <div class="vp-modal" role="dialog" aria-modal="true">
      <div class="vp-header">
        <h3>{{ t('selectVoice') }}</h3>
        <button class="vp-close" data-track="close_voice_picker" data-track-params='{"via":"button"}' @click="closeVoicePicker">✕</button>
      </div>
      <div class="vp-search">
        <input
          :value="query"
          type="text"
          :placeholder="t('searchVoice')"
          @input="onVoiceSearch(($event.target as HTMLInputElement).value)"
        />
      </div>
      <div class="vp-tabs">
        <div
          v-for="g in appState.voiceCatalog?.languages || []"
          :key="g.code"
          class="vp-tab"
          :class="{ active: g.code === activeLang }"
          data-track="voice_picker_lang"
          :data-track-params="JSON.stringify({ lang_group: g.code })"
          @click="activeLang = g.code"
        >
          {{ g.label }}<span class="vp-count">{{ g.count }}</span>
        </div>
      </div>
      <p v-if="activeGroupAllIncompatible" class="vp-tip" data-track="voice_incompatible_group">
        {{ tf('voiceIncompatibleGroup', { lang: targetLangLabel }) }}
      </p>
      <div class="vp-grid">
        <div v-if="!filteredVoices.length" class="vp-empty">{{ t('voiceEmpty') }}</div>
        <div
          v-for="v in filteredVoices"
          :key="v.id"
          class="vp-card"
          :class="{ selected: v.id === selectedId, incompatible: !isVoiceCompatible(v) }"
          :aria-disabled="!isVoiceCompatible(v)"
          data-track="select_voice"
          :data-track-params="JSON.stringify({ voice_id: v.id, compatible: isVoiceCompatible(v) })"
          @click="pickVoice(v)"
        >
          <div class="vp-card-top">
            <span class="vp-card-name">{{ v.name }}</span>
            <span class="vp-card-region">{{ v.region }}</span>
          </div>
          <div class="vp-tags">
            <span class="vp-tag" :class="'gender-' + v.gender">{{ v.gender === 'female' ? t('voiceGenderFemale') : t('voiceGenderMale') }}</span>
            <span v-for="(s, i) in (v.style_tags || []).slice(0, 3)" :key="i" class="vp-tag">{{ s }}</span>
            <span v-if="!isVoiceCompatible(v)" class="vp-tag vp-tag-warn">{{ t('voiceIncompatible') }}</span>
          </div>
          <button
            class="vp-preview-btn"
            :class="{ playing: playingId === v.id }"
            data-track="preview_voice"
            :data-track-params="JSON.stringify({ voice_id: v.id })"
            @click.stop="previewVoice(v.id)"
          >
            {{ playingId === v.id ? '⏸ ' + t('previewStop') : '▶ ' + t('previewPlay') }}
          </button>
        </div>
      </div>
      <div class="vp-selection">
        <div class="vp-current">{{ t('currentSelection') }}: <b>{{ selectedVoiceName }}</b></div>
        <div class="vp-actions">
          <button class="vp-btn vp-btn-cancel" data-track="close_voice_picker" data-track-params='{"via":"cancel"}' @click="closeVoicePicker">{{ t('cancel') }}</button>
          <button class="vp-btn vp-btn-confirm" data-track="confirm_voice" @click="confirmVoiceSelection">{{ t('confirmSelection') }}</button>
        </div>
      </div>
    </div>
  </div>
</template>
