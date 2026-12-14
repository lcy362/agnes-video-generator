import { describe, expect, it } from 'vitest'

import {
  KNOWN_PAID_VIDEO_MODELS,
  isPaidVideoModel,
  isPaidVideoTask,
} from './paidVideo'

// 与后端 VIDEO_MODEL_CAPABILITIES 同形的子集
const CAPS = {
  'agnes-video-2.5-flash': { price: 'free' },
  'agnes-video-2.5': { price: 'paid' },
  'agnes-video-3.0-preview': { price: 'free', limited: true },
}

describe('isPaidVideoModel', () => {
  it('reads the price of the capability table', () => {
    expect(isPaidVideoModel('agnes-video-2.5', CAPS)).toBe(true)
    expect(isPaidVideoModel('agnes-video-2.5-flash', CAPS)).toBe(false)
  })

  it('treats a limited free model as free', () => {
    expect(isPaidVideoModel('agnes-video-3.0-preview', CAPS)).toBe(false)
  })

  it('still recognises the known paid model when the table is missing it', () => {
    // 能力表未加载 / 未收录时不能把付费模型当免费，否则会放开快速重试
    expect(isPaidVideoModel('agnes-video-2.5', {})).toBe(true)
    expect(isPaidVideoModel('agnes-video-2.5', undefined)).toBe(true)
  })

  it('does not guess for an unknown model', () => {
    expect(isPaidVideoModel('some-private-model', CAPS)).toBe(false)
    expect(isPaidVideoModel('some-private-model', undefined)).toBe(false)
  })

  it('ignores empty input and surrounding spaces', () => {
    expect(isPaidVideoModel('', CAPS)).toBe(false)
    expect(isPaidVideoModel('   ', CAPS)).toBe(false)
    expect(isPaidVideoModel(' agnes-video-2.5 ', CAPS)).toBe(true)
    expect(isPaidVideoModel(' agnes-video-2.5 ', {})).toBe(true)
  })

  it('keeps the fallback list aligned with the known paid model', () => {
    expect(KNOWN_PAID_VIDEO_MODELS).toContain('agnes-video-2.5')
    expect(KNOWN_PAID_VIDEO_MODELS).not.toContain('agnes-video-2.5-flash')
  })
})

describe('isPaidVideoTask', () => {
  it('treats the whole Infistar lane as paid regardless of the model', () => {
    // Infistar 的模型不在 Agnes 能力表里，只能靠档位判定
    expect(isPaidVideoTask('infistar', 'jimeng-video-3.0', CAPS)).toBe(true)
    expect(isPaidVideoTask('Infistar', 'jimeng-video-3.0', undefined)).toBe(true)
  })

  it('falls back to the model on the free lane', () => {
    expect(isPaidVideoTask('agnes', 'agnes-video-2.5', CAPS)).toBe(true)
    expect(isPaidVideoTask('agnes', 'agnes-video-2.5-flash', CAPS)).toBe(false)
  })

  it('judges an Infistar task from the snapshot, not the current lane', () => {
    // 任务建在付费档、之后用户切回免费档：该任务仍是付费，不给快速重试
    expect(isPaidVideoTask('infistar', 'jimeng-video-3.0', CAPS)).toBe(true)
  })

  it('does not suppress an empty or unknown snapshot', () => {
    expect(isPaidVideoTask('', '', CAPS)).toBe(false)
    expect(isPaidVideoTask('agnes', 'unknown-model', CAPS)).toBe(false)
  })
})
