<script setup lang="ts">
/**
 * 模真真合作入口（2026-12 免费资源互推）。
 *
 * 在「填 API 地址」或「选模型」的位置显示一行「查真假、比价格」入口，
 * 统一使用项目专属推广链接（不出现裸域名链接）。文案走 i18n（`mozhenzhenHint` /
 * `mozhenzhenEntry`），点击经全局 `[data-track]` 代理上报 `ui_click`。
 *
 * 用法：`<MozhenzhenEntry placement="simple_model" />`。
 */
import { t } from '@/i18n'

const props = withDefaults(defineProps<{ placement: string }>(), { placement: 'unknown' })

const MOZHENZHEN_URL = 'https://mozhenzhen.com/go/agnes-video-generator'
</script>

<template>
  <p class="mozhenzhen-entry flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[10.5px] leading-tight text-muted">
    <span>{{ t('mozhenzhenHint') }}</span>
    <a
      :href="MOZHENZHEN_URL"
      target="_blank"
      rel="sponsored noopener noreferrer"
      class="text-accent underline underline-offset-2 transition-colors hover:text-ink"
      data-track="partner_click"
      :data-track-params="JSON.stringify({ partner: 'mozhenzhen', placement: props.placement })"
    >{{ t('mozhenzhenEntry') }} ↗</a>
  </p>
</template>
