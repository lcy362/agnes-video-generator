/**
 * What's New 已读状态（localStorage）。
 *
 * 只记录「上次打开时看到的最新条目 id」：
 * - 有更新的条目时，页脚入口显示一个小圆点（不弹窗、不打扰）；
 * - 打开弹窗即视为已读并写入标记；
 * - localStorage 不可用（隐私模式等）时一律视为无未读，不抛异常。
 */

const STORAGE_KEY = 'agnes.whatsnew.seen'

export type SeenStorage = Pick<Storage, 'getItem' | 'setItem'>

function defaultStorage(): SeenStorage | null {
  try {
    return typeof localStorage !== 'undefined' ? localStorage : null
  } catch {
    return null
  }
}

/** 读取已读的最新条目 id；无记录或读取失败返回空串 */
export function getSeenWhatsNewId(storage: SeenStorage | null = defaultStorage()): string {
  if (!storage) return ''
  try {
    return storage.getItem(STORAGE_KEY) || ''
  } catch {
    return ''
  }
}

/** 标记已读到指定条目 id（写入失败静默忽略） */
export function markWhatsNewSeen(id: string, storage: SeenStorage | null = defaultStorage()): void {
  if (!id || !storage) return
  try {
    storage.setItem(STORAGE_KEY, id)
  } catch {
    /* 隐私模式 / 配额满：忽略 */
  }
}

/** 是否有比已读标记更新的条目（无存储能力时返回 false，避免常驻红点） */
export function isWhatsNewUnseen(
  latestId: string,
  storage: SeenStorage | null = defaultStorage(),
): boolean {
  if (!latestId || !storage) return false
  return getSeenWhatsNewId(storage) !== latestId
}
