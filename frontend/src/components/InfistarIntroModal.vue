<script setup lang="ts">
/**
 * Infistar 一次性介绍弹窗（v8.3.0）
 *
 * 触发时机：任意类型的任务**首次成功出片后**弹出一次。
 *
 * 三条准入条件（缺一不可）：
 * 1. 用户**没有**配置过 Infistar（已配置的人不需要被介绍）；
 * 2. 用户**没有**看过这个弹窗（`localStorage` 一次性标记）；
 * 3. 用户**没有**主动切到过 Infistar（切过说明已经知道，不该再打扰）。
 *
 * 关闭方式：右上角 ✕ / 「以后再说」/ 点击遮罩 / ESC；也可点「去设置」直接打开
 * 设置抽屉并跳到供应商管理区。
 *
 * 文案与设置页的供应商说明**同一口径**（见 i18n 的 infistarCardDesc）。
 */
import { computed, ref } from 'vue'
import { t } from '@/i18n'
import { appState } from '@/store'
import { useModalA11y } from '@/composables/useModalA11y'
import { useGa } from '@/composables/useGa'

const DISMISS_KEY = 'infistar_intro_seen'
const SWITCHED_KEY = 'infistar_ever_switched'

const visible = ref(false)
const { trackEvent } = useGa()
const { containerRef } = useModalA11y(visible, dismiss)

/** 是否满足展示条件（纯函数，便于测试） */
function shouldShow(infistarConfigured: boolean): boolean {
  if (infistarConfigured) return false
  try {
    if (localStorage.getItem(DISMISS_KEY) === '1') return false
    if (localStorage.getItem(SWITCHED_KEY) === '1') return false
  } catch {
    // 隐私模式读不到 localStorage：宁可不弹，也不要每次成功都弹
    return false
  }
  return true
}

/**
 * 由任务成功回调调用。
 * @param infistarConfigured 当前是否已配置 Infistar
 */
function maybeShow(infistarConfigured: boolean) {
  if (visible.value) return
  if (!shouldShow(infistarConfigured)) return
  visible.value = true
  trackEvent('infistar_intro_shown', {})
}

function dismiss() {
  if (!visible.value) return
  visible.value = false
  try {
    localStorage.setItem(DISMISS_KEY, '1')
  } catch {
    /* 写不了也不影响本次关闭 */
  }
  trackEvent('infistar_intro_dismiss', {})
}

/** 去设置：关闭弹窗 → 打开设置抽屉 → 滚到供应商管理区 */
function goSettings() {
  visible.value = false
  try {
    localStorage.setItem(DISMISS_KEY, '1')
  } catch {
    /* ignore */
  }
  trackEvent('infistar_intro_click', { target: 'settings' })
  appState.settingsOpen = true
  // 设置抽屉内滚动到 Infistar 供应商卡片（等抽屉挂载后再滚）
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      document.querySelector('[data-track="infistar_provider"]')
        ?.scrollIntoView({ block: 'center', behavior: 'smooth' })
    })
  })
}

/** 去注册（带专属参数） */
function goRegister() {
  trackEvent('infistar_intro_click', { target: 'register' })
}

/** 供父组件在任务成功时调用 */
defineExpose({ maybeShow })

const title = computed(() => t('infistarIntroTitle'))
</script>

<template>
  <teleport to="body">
    <div
      v-if="visible"
      ref="containerRef"
      class="modal-backdrop"
      role="dialog"
      aria-modal="true"
      :aria-label="title"
    >
      <div class="absolute inset-0" @click="dismiss"></div>
      <div class="modal max-w-md p-5">
        <div class="mb-3 flex items-start justify-between gap-3">
          <div class="min-w-0">
            <h3 class="text-[13.5px] font-semibold tracking-[-0.01em] text-ink">{{ title }}</h3>
            <p class="mt-1 text-[11px] text-muted">{{ t('infistarIntroSubtitle') }}</p>
          </div>
          <button
            class="btn btn-quiet h-7 w-7 shrink-0 px-0 text-[14px] leading-none"
            :aria-label="t('cancel')"
            @click="dismiss"
          >✕</button>
        </div>

        <p class="text-[12px] leading-relaxed text-ink-2">{{ t('infistarIntroBody') }}</p>
        <p class="mt-2 text-[11px] leading-relaxed text-muted">{{ t('infistarIntroFree') }}</p>

        <div class="mt-5 flex flex-wrap items-center gap-2">
          <button class="btn btn-primary btn-sm" @click="goSettings">
            {{ t('infistarIntroGoSettings') }}
          </button>
          <a
            href="https://www.infistar.cc/register?aff=QKXYFA2A&ref_source=link"
            target="_blank"
            rel="sponsored noopener noreferrer"
            class="btn btn-quiet btn-sm text-accent"
            @click="goRegister"
          >{{ t('infistarIntroGoRegister') }}</a>
          <button class="btn btn-quiet btn-sm ms-auto" @click="dismiss">
            {{ t('infistarIntroLater') }}
          </button>
        </div>
      </div>
    </div>
  </teleport>
</template>
