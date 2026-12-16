/**
 * What's New 模块单测：内容数据约束、本地化回退、链接解析与已读状态。
 *
 * 内容更新时只需保证本测试通过（不涉及主流程）。
 */
import { describe, expect, it } from 'vitest'
import { WHATS_NEW_ITEMS, WHATS_NEW_MAX_ITEMS } from './items'
import {
  latestWhatsNewId,
  localizeWhatsNewItem,
  pickLocalizedText,
  resolveWhatsNewLink,
  sortedWhatsNewItems,
} from './content'
import { getSeenWhatsNewId, isWhatsNewUnseen, markWhatsNewSeen, type SeenStorage } from './seen'

function createStorage(initial: Record<string, string> = {}): SeenStorage & { data: Map<string, string> } {
  const data = new Map(Object.entries(initial))
  return {
    data,
    getItem: (key) => (data.has(key) ? data.get(key)! : null),
    setItem: (key, value) => {
      data.set(key, value)
    },
  }
}

describe('What\'s New 数据约束', () => {
  it('最多展示固定条数，且按日期倒序', () => {
    const items = sortedWhatsNewItems()
    expect(items.length).toBeGreaterThan(0)
    expect(items.length).toBeLessThanOrEqual(WHATS_NEW_MAX_ITEMS)
    for (let i = 1; i < items.length; i++) {
      expect(items[i - 1].date >= items[i].date).toBe(true)
    }
  })

  it('超出上限时只保留最新的若干条', () => {
    const many = Array.from({ length: WHATS_NEW_MAX_ITEMS + 3 }, (_, i) => ({
      ...WHATS_NEW_ITEMS[0],
      id: `item-${i}`,
      date: `2026-01-${String(i + 1).padStart(2, '0')}`,
    }))
    const items = sortedWhatsNewItems(many)
    expect(items).toHaveLength(WHATS_NEW_MAX_ITEMS)
    expect(items[0].date).toBe(`2026-01-${String(WHATS_NEW_MAX_ITEMS + 3).padStart(2, '0')}`)
  })

  it('每条内容都有唯一 id、合法日期与中英文案', () => {
    const ids = new Set<string>()
    for (const item of WHATS_NEW_ITEMS) {
      expect(ids.has(item.id)).toBe(false)
      ids.add(item.id)
      expect(item.date).toMatch(/^\d{4}-\d{2}-\d{2}$/)
      expect(['project', 'site']).toContain(item.kind)
      expect(item.title.zh.trim()).not.toBe('')
      expect(item.title.en.trim()).not.toBe('')
      expect(item.summary.zh.trim()).not.toBe('')
      expect(item.summary.en.trim()).not.toBe('')
      if (item.link) {
        expect(item.link.startsWith('/') || /^https?:\/\//.test(item.link)).toBe(true)
      }
    }
  })
})

describe('What\'s New 本地化与链接', () => {
  it('有对应语言用对应语言，其余回退 en 再回退 zh', () => {
    const text = { zh: '中文', en: 'English' }
    expect(pickLocalizedText(text, 'zh')).toBe('中文')
    expect(pickLocalizedText(text, 'en-US')).toBe('English')
    expect(pickLocalizedText(text, 'ja')).toBe('English')
    expect(pickLocalizedText({ zh: '中文', en: '' }, 'ja')).toBe('中文')
    expect(pickLocalizedText({ zh: '中文', en: 'English', ja: '日本語' }, 'ja')).toBe('日本語')
  })

  it('官网路径补语言前缀，外链原样保留', () => {
    expect(resolveWhatsNewLink('https://github.com/lcy362/agnes-video-generator/releases')).toBe(
      'https://github.com/lcy362/agnes-video-generator/releases',
    )
    expect(resolveWhatsNewLink('/demo')).toMatch(/^https:\/\/video\.lichuanyang\.top\/[a-z]{2}\/demo$/)
    expect(resolveWhatsNewLink('')).toBe('')
  })

  it('本地化条目输出标题、摘要与解析后的链接', () => {
    const raw = {
      id: 'x',
      date: '2026-12-16',
      kind: 'site' as const,
      title: { zh: '标题', en: 'Title' },
      summary: { zh: '摘要', en: 'Summary' },
      link: '/demo',
    }
    const zh = localizeWhatsNewItem(raw, 'zh')
    expect(zh.title).toBe('标题')
    expect(zh.summary).toBe('摘要')
    expect(zh.link).toContain('/demo')
    expect(localizeWhatsNewItem(raw, 'fr').title).toBe('Title')
  })
})

describe('What\'s New 已读状态', () => {
  it('首次访问视为有未读，标记后清除', () => {
    const storage = createStorage()
    expect(isWhatsNewUnseen('v2', storage)).toBe(true)
    expect(getSeenWhatsNewId(storage)).toBe('')
    markWhatsNewSeen('v2', storage)
    expect(getSeenWhatsNewId(storage)).toBe('v2')
    expect(isWhatsNewUnseen('v2', storage)).toBe(false)
  })

  it('出现更新的条目后重新显示未读', () => {
    const storage = createStorage()
    markWhatsNewSeen('v1', storage)
    expect(isWhatsNewUnseen('v2', storage)).toBe(true)
    expect(isWhatsNewUnseen('v1', storage)).toBe(false)
  })

  it('无存储能力或读写抛错时不报错、不常驻未读', () => {
    expect(isWhatsNewUnseen('v1', null)).toBe(false)
    expect(getSeenWhatsNewId(null)).toBe('')
    expect(() => markWhatsNewSeen('v1', null)).not.toThrow()

    const broken: SeenStorage = {
      getItem: () => {
        throw new Error('denied')
      },
      setItem: () => {
        throw new Error('denied')
      },
    }
    expect(getSeenWhatsNewId(broken)).toBe('')
    expect(isWhatsNewUnseen('v1', broken)).toBe(true)
    expect(() => markWhatsNewSeen('v1', broken)).not.toThrow()
  })

  it('latestWhatsNewId 返回日期最新的一条', () => {
    expect(latestWhatsNewId(WHATS_NEW_ITEMS)).toBe(sortedWhatsNewItems(WHATS_NEW_ITEMS, 1)[0].id)
    expect(latestWhatsNewId([])).toBe('')
  })
})
