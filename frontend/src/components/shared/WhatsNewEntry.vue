<script setup lang="ts">
/**
 * What's New 页脚入口 + 轻量弹窗。
 *
 * 设计目标：低存在感、零业务耦合。
 * - 入口只是页脚「更多资源」里的一行小字，有新内容时多一个 5px 圆点；
 * - 点击才打开弹窗，按日期倒序展示最近 5 条项目 / 官网重点更新；
 * - 内容与已读逻辑都在 `@/whatsNew/*`，本组件不依赖 store、后端或任务流。
 */
import { computed, ref } from 'vue'
import { currentLang, t } from '@/i18n'
import { useModalA11y } from '@/composables/useModalA11y'
import { latestWhatsNewId, localizeWhatsNewItem, sortedWhatsNewItems } from '@/whatsNew/content'
import { isWhatsNewUnseen, markWhatsNewSeen } from '@/whatsNew/seen'

const latestId = latestWhatsNewId()
const unseen = ref(isWhatsNewUnseen(latestId))
const visible = ref(false)

const items = computed(() =>
  sortedWhatsNewItems().map((item) => localizeWhatsNewItem(item, currentLang.value)),
)

const { containerRef } = useModalA11y(visible, close)

function open() {
  visible.value = true
  if (latestId) {
    markWhatsNewSeen(latestId)
    unseen.value = false
  }
}

function close() {
  visible.value = false
}
</script>

<template>
  <button
    v-if="items.length"
    type="button"
    class="whatsnew-trigger"
    :aria-label="t('whatsNew.title')"
    data-track="open_whats_new"
    @click="open"
  >
    <span>{{ t('whatsNew.title') }}</span>
    <span v-if="unseen" class="whatsnew-dot" aria-hidden="true"></span>
  </button>

  <teleport to="body">
    <div
      v-if="visible"
      ref="containerRef"
      class="modal-backdrop"
      role="dialog"
      aria-modal="true"
      :aria-label="t('whatsNew.title')"
      @click.self="close"
    >
      <div class="modal max-h-[85vh] w-full max-w-lg overflow-y-auto p-5 sm:p-6">
        <div class="mb-4 flex items-start justify-between gap-4">
          <div class="min-w-0">
            <h3 class="text-[14px] font-semibold leading-snug tracking-[-0.01em] text-ink">
              {{ t('whatsNew.title') }}
            </h3>
            <p class="mt-1 text-[11.5px] leading-relaxed text-muted">{{ t('whatsNew.subtitle') }}</p>
          </div>
          <button
            type="button"
            class="btn btn-quiet h-8 w-8 shrink-0 px-0 text-[15px]"
            :aria-label="t('close')"
            data-track="close_whats_new"
            @click="close"
          >✕</button>
        </div>

        <ol class="wn-list">
          <li v-for="item in items" :key="item.id" class="wn-item">
            <div class="wn-meta">
              <span class="mono text-[10.5px] tracking-wide text-muted">{{ item.date }}</span>
              <span class="chip">{{ t(item.kind === 'project' ? 'whatsNew.kindProject' : 'whatsNew.kindSite') }}</span>
            </div>
            <h4 class="mt-1.5 text-[12.5px] font-medium leading-snug text-ink">
              <a
                v-if="item.link"
                :href="item.link"
                target="_blank"
                rel="noopener"
                class="wn-link"
                data-track="whats_new_link"
                :data-track-params="JSON.stringify({ kind: item.kind, id: item.id })"
              >{{ item.title }} <span aria-hidden="true">↗</span></a>
              <span v-else>{{ item.title }}</span>
            </h4>
            <p class="mt-1 text-[11.5px] leading-relaxed text-ink-2">{{ item.summary }}</p>
          </li>
        </ol>
      </div>
    </div>
  </teleport>
</template>

<style scoped>
.whatsnew-trigger {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--color-muted);
  transition: color var(--dur-short) var(--ease-out);
}

.whatsnew-trigger:hover,
.whatsnew-trigger:focus-visible {
  color: var(--color-ink-2);
}

.whatsnew-dot {
  width: 5px;
  height: 5px;
  flex: 0 0 auto;
  border-radius: 9999px;
  background: var(--color-accent);
}

.wn-list {
  display: flex;
  flex-direction: column;
}

.wn-item {
  padding: 12px 0;
  border-top: 1px solid color-mix(in oklab, var(--color-rule) 70%, transparent);
}

.wn-item:first-child {
  padding-top: 2px;
  border-top: 0;
}

.wn-item:last-child {
  padding-bottom: 0;
}

.wn-meta {
  display: flex;
  align-items: center;
  gap: 8px;
}

.wn-link {
  color: inherit;
  text-decoration: none;
  transition: color var(--dur-short) var(--ease-out);
}

.wn-link:hover,
.wn-link:focus-visible {
  color: var(--color-accent);
}
</style>
