/**
 * What's New 查询辅助（纯函数，便于单测）。
 *
 * 只依赖内容源与站点链接工具，不读写应用状态、不调用后端。
 */

import { siteUrl } from '@/utils/siteLinks'
import { WHATS_NEW_ITEMS, WHATS_NEW_MAX_ITEMS, type LocalizedText, type WhatsNewItem } from './items'

/** 按日期倒序取最近 N 条（默认上限 WHATS_NEW_MAX_ITEMS） */
export function sortedWhatsNewItems(
  items: readonly WhatsNewItem[] = WHATS_NEW_ITEMS,
  limit: number = WHATS_NEW_MAX_ITEMS,
): WhatsNewItem[] {
  return [...items]
    .sort((a, b) => b.date.localeCompare(a.date))
    .slice(0, Math.max(0, limit))
}

/** 最新一条的 id（用于未读判定）；内容为空时返回空串 */
export function latestWhatsNewId(items: readonly WhatsNewItem[] = WHATS_NEW_ITEMS): string {
  return sortedWhatsNewItems(items, 1)[0]?.id || ''
}

/** 按当前语言取文案：精确匹配 → 语言主码 → en → zh */
export function pickLocalizedText(text: LocalizedText, lang: string): string {
  const exact = lang && text[lang]
  if (exact) return exact
  const base = (lang || 'zh').split('-')[0]
  return text[base] || text.en || text.zh || ''
}

/** 解析可选链接：http(s) 原样返回，其余按官网路径补语言前缀 */
export function resolveWhatsNewLink(link?: string): string {
  if (!link) return ''
  if (/^https?:\/\//i.test(link)) return link
  return siteUrl(link)
}

export interface LocalizedWhatsNewItem {
  id: string
  date: string
  kind: WhatsNewItem['kind']
  title: string
  summary: string
  link: string
}

/** 输出可直接渲染的本地化条目 */
export function localizeWhatsNewItem(item: WhatsNewItem, lang: string): LocalizedWhatsNewItem {
  return {
    id: item.id,
    date: item.date,
    kind: item.kind,
    title: pickLocalizedText(item.title, lang),
    summary: pickLocalizedText(item.summary, lang),
    link: resolveWhatsNewLink(item.link),
  }
}
