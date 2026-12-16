/**
 * What's New 内容源（本项目 + 官网的重点更新）。
 *
 * 维护约定（只改这一个文件即可更新内容）：
 * - 每条更新就地写 zh / en 两套文案，其余语言自动回退 en → zh；
 * - 新增条目放在数组最前，`date` 用 `YYYY-MM-DD`，`id` 稳定且唯一（用于已读判定），
 *   展示层按日期倒序并截断到 WHATS_NEW_MAX_ITEMS 条，最旧的会自动隐藏；
 * - `link` 可选：以 `/` 开头按官网路径补当前语言前缀，`http(s)` 原样打开；
 * - 更新后运行 `cd frontend && npm run build` 重新生成 static/ 产物即可，
 *   不涉及后端、任务流与配置。
 */

export type WhatsNewKind = 'project' | 'site'

export interface LocalizedText {
  zh: string
  en: string
  [lang: string]: string | undefined
}

export interface WhatsNewItem {
  /** 稳定唯一 id（如 `2026-12-15-diagnostics-retry`），已读标记依赖它 */
  id: string
  /** 发布日期 YYYY-MM-DD */
  date: string
  kind: WhatsNewKind
  title: LocalizedText
  summary: LocalizedText
  /** 可选详情链接：`/` 开头视为官网路径；`http(s)` 原样打开 */
  link?: string
}

/** 最多展示的条目数：保持模块轻量，不喧宾夺主 */
export const WHATS_NEW_MAX_ITEMS = 5

/** 内容列表（最新的放最前） */
export const WHATS_NEW_ITEMS: WhatsNewItem[] = [
  {
    id: '2026-12-15-diagnostics-retry',
    date: '2026-12-15',
    kind: 'project',
    title: {
      zh: '任务诊断与重试更准确',
      en: 'Clearer diagnostics and retries',
    },
    summary: {
      zh: '分镜为空时在脚本阶段直接提示并重试，不再拖到拼接阶段才报错；诊断报告新增所用量模型信息。',
      en: 'An empty storyboard now stops at the script step with a clear retry, and diagnostic reports also list the models used.',
    },
    link: 'https://github.com/lcy362/agnes-video-generator/releases',
  },
  {
    id: '2026-12-04-queue-retry',
    date: '2026-12-04',
    kind: 'project',
    title: {
      zh: '排队重试更省心',
      en: 'Less waiting on queue retries',
    },
    summary: {
      zh: '长任务模式可按累计等待时长延长重试预算；快速重试支持自动接力，上游排队时不必一直守着。',
      en: 'Long-task mode extends the retry budget by total wait time, and fast retry can chain rounds automatically while upstream is busy.',
    },
    link: 'https://github.com/lcy362/agnes-video-generator/releases',
  },
  {
    id: '2026-12-01-jimeng-guide',
    date: '2026-12-01',
    kind: 'site',
    title: {
      zh: '即梦协作指南上线',
      en: 'Jimeng workflow guide is live',
    },
    summary: {
      zh: '官网新增即梦工作流指南与常见问题，外部素材模式怎么用、遇到排队怎么办都能查到。',
      en: 'The official site now has a Jimeng workflow guide and FAQ covering external-asset mode and queue troubleshooting.',
    },
    link: '/guides/jimeng-workflow',
  },
  {
    id: '2026-11-20-site-demo',
    date: '2026-11-20',
    kind: 'site',
    title: {
      zh: '在线体验与场景指南',
      en: 'Online demo and scenario guides',
    },
    summary: {
      zh: '不想本地部署也可以先在官网在线体验，或浏览分场景用法与提示词建议。',
      en: 'Try it online without local setup, or browse scenario guides and prompt tips on the official site.',
    },
    link: '/demo',
  },
]
