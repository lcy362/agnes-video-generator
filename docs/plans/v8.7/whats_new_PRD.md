# v8.7 What's New 模块 PRD

> 状态：🟢 已实施
> 关联：`docs/public/release-notes/`、`frontend/src/utils/siteLinks.ts`
> 用户诉求（2026-12-16）：新增 What's New 模块，承载本项目与官网的重点更新；内容精简、不抢主要注意力；与其它模块解耦，更新内容时无需回归主流程。

---

## 一、方案

- **入口**：主页与进度页页脚的「更多资源」一行内，新增一个小字按钮；有新条目时仅多一个 5px 琥珀色小圆点，不自动弹窗、不占主视觉。
- **弹窗**：点击入口后才打开，轻量列表展示最近最多 5 条更新；每条包含日期、类型标签（项目 / 官网）、标题、一句摘要，以及可选的外链。支持 ✕、遮罩、ESC 关闭（复用 `useModalA11y`）。
- **内容源**：集中在 `frontend/src/whatsNew/items.ts` 一个文件，每条自带 `zh` / `en` 两套文案，其余语言自动回退 `en → zh`；`link` 以 `/` 开头时按官网路径自动补当前语言前缀。
- **已读**：`localStorage['agnes.whatsnew.seen']` 记录上次打开时看到的最新条目 `id`；有更新的条目时入口才亮小圆点；localStorage 不可用时视为无未读，不报错。
- **埋点**：`open_whats_new`、`close_whats_new`、`whats_new_link`（走全局 `data-track` 委托）。

## 二、更新方式

1. 编辑 `frontend/src/whatsNew/items.ts`：新条目放在数组最前，填写 `id`（唯一）、`date`（`YYYY-MM-DD`）、`kind`（`project` / `site`）、`title.zh/en`、`summary.zh/en` 与可选 `link`；
2. `cd frontend && npm test -- src/whatsNew/whatsNew.test.ts`（校验条数上限、排序、id 唯一、日期与双语文案）；
3. `cd frontend && npm run build` 重新生成 `static/` 产物。

不涉及后端、API、任务流、路由、store 与配置，无需执行大版本回归或主流程测试。

## 三、实现

| 文件 | 变更 |
|---|---|
| `frontend/src/whatsNew/items.ts` | 新增：内容模型与内容列表（`WHATS_NEW_MAX_ITEMS = 5`），唯一需要维护的文件 |
| `frontend/src/whatsNew/content.ts` | 新增：排序截断、本地化回退、链接解析 |
| `frontend/src/whatsNew/seen.ts` | 新增：localStorage 未读 / 已读标记 |
| `frontend/src/whatsNew/whatsNew.test.ts` | 新增：模块单测（10 例） |
| `frontend/src/components/shared/WhatsNewEntry.vue` | 新增：页脚入口 + 弹窗 |
| `frontend/src/App.vue`、`frontend/src/components/ProgressPage.vue` | 仅在「更多资源」页脚挂载 `<WhatsNewEntry />` |
| `frontend/src/i18n/langs/*.json`（22 语言） | 新增 `whatsNew.title` / `subtitle` / `kindProject` / `kindSite` |

## 四、验收

| 编号 | 场景 | 预期 |
|---|---|---|
| WN1 | 打开主页 / 进度页 | 页脚「更多资源」出现 What's New 小字入口，不与主操作争抢视觉 |
| WN2 | 首次访问或新增条目后 | 入口旁显示 5px 小圆点；打开一次后消失，刷新不复现 |
| WN3 | 点击入口 | 弹窗展示按日期倒序的最多 5 条更新；✕ / 遮罩 / ESC 均可关闭 |
| WN4 | 条目带链接 | 新标签页打开；官网路径带当前语言前缀 |
| WN5 | 修改 `items.ts` 并 build | 仅内容与静态产物变化，主流程、接口与其它页面行为不变 |

## 五、隔离性

- 不读写 `appState`，不调用任何 `/api/*`，不改路由 hash 与任务状态；
- 模块代码全部位于 `frontend/src/whatsNew/` 与单个组件文件内；
- 弹窗只在用户点击时渲染；列表为空时入口自动隐藏；
- 即使 localStorage 读写抛错也不阻断页面，仅不显示未读提示。
