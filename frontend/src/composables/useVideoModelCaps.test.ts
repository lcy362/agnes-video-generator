/**
 * 视频模型「付费 / 免费」判定回归（v8.6）：
 *
 * 现象：付费档（Infistar）下，简单视频的模型下拉把整份目录都标成「免费」。
 * 根因：`isPaidTag()` 只读本地能力表 `price`，而 Infistar 模型不在能力表里，
 * 于是落到 `model === 'agnes-video-2.5'` 兜底 → false。
 *
 * 口径：档位（modelProviders.video）决定 Infistar 目录是否收费；Agnes 侧仍以
 * 能力表 `price` 为准，且不能把 Agnes 的免费模型误标成付费。
 */
import { afterEach, describe, expect, it } from 'vitest'

import { appState } from '@/store'
import { useVideoModelCaps } from './useVideoModelCaps'

const CAPS = {
  'agnes-video-2.5': {
    label: 'Video 2.5',
    price: 'paid',
    price_text: { zh: '按秒计费', en: 'Billed per second' },
  },
  'agnes-video-2.5-flash': {
    label: 'Video 2.5 Flash',
    price: 'free',
    price_text: { zh: '免费（限时）', en: 'Free (limited time)' },
  },
}

function setup(provider: 'agnes' | 'infistar') {
  appState.modelProviders.video = provider
  appState.videoCapabilities = { ...CAPS }
  return useVideoModelCaps()
}

afterEach(() => {
  appState.modelProviders.video = 'agnes'
  appState.videoCapabilities = {}
})

describe('isPaidTag（免费档 · Agnes）', () => {
  it('能力表 price=paid / free 各自生效', () => {
    const caps = setup('agnes')
    expect(caps.isPaidTag('agnes-video-2.5')).toBe(true)
    expect(caps.isPaidTag('agnes-video-2.5-flash')).toBe(false)
  })

  it('无能力元数据的 Agnes 新模型不臆断为付费，并保留「未适配」提示', () => {
    const caps = setup('agnes')
    expect(caps.isPaidTag('agnes-video-9.9')).toBe(false)
    expect(caps.isAdapted('agnes-video-9.9')).toBe(false)
  })
})

describe('isPaidTag（付费档 · Infistar）', () => {
  it('目录里的模型一律付费（含可自由填写的模型 ID）', () => {
    const caps = setup('infistar')
    for (const model of ['jimeng-video-3.0', 'minimax-h3', 'viduq3-turbo', 'any-custom-model-id']) {
      expect(caps.isPaidTag(model)).toBe(true)
      // 付费档不套能力表（时长/分辨率自由输入），因此不算「未适配」
      expect(caps.isAdapted(model)).toBe(true)
      // 无 price_text 时不再回落到硬编码英文 "Paid"
      expect(caps.priceText(model)).toBe('')
    }
  })

  it('档位残留的 Agnes 免费模型仍按免费处理', () => {
    const caps = setup('infistar')
    expect(caps.isPaidTag('agnes-video-2.5-flash')).toBe(false)
  })
})
