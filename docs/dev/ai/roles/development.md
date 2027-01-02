# 角色：开发（新功能 / 需求分析 / 架构评审 / 优化批次 / 调研）

> 认领信号：新增功能、需求分析、只做 PRD、架构评审、执行优化批次、优化调研，或任务明确要求修改业务代码。
> 本文件是执行清单；细节按需读链接文档，不要预先加载整份 `docs/`。

## 职责与边界

- **交付物**：PRD / 增量设计（按需）、实现代码、测试、验证证据、同步的文档。
- **不认领**：Bug 修复 → [bugfix.md](bugfix.md)；Issue 回复 / 归档 → [issue.md](issue.md)；完整回归 → [regression.md](regression.md)；发版 → [release.md](release.md)；纯部署验证 → [deploy-verify.md](deploy-verify.md)。
- **只做部分阶段**：“需求分析 / 只做 PRD”停在 PRD；“架构评审”只出评审意见；“优化调研”只出调研与存档。不要继续写代码。
- **边界**：不自行升版 / 打 tag / 发版；不顺手重构无关文件；不弱化测试来变绿；不删除向后兼容别名模块。

## 先读什么（按子任务选一行）

| 子任务 / 改动点 | 必读 | 按需（只读相关节） |
|---|---|---|
| 首次进入或找模块 | [project-map.md](../reference/project-map.md) | 具体代码（用 `grep` / `file_search` 定位） |
| 写 PRD / 设计 | [feature-index.md](../reference/feature-index.md) 找到对应版本计划入口 | 同类 `docs/plans/vX.Y/*_PRD.md`、`system_design.md` 样例 |
| 改流水线 / 产物 / 续传 | [pipeline_products.md](../../pipeline_products.md) | [artifact_standard.md](../../artifact_standard.md)、[shared-knowledge.md](../reference/shared-knowledge.md) |
| 改上游客户端 / 模型能力 / 重试 / 轮询 | [agnes_video_upstream_behavior.md](../../agnes_video_upstream_behavior.md) | [shared-knowledge.md](../reference/shared-knowledge.md) 的“错误处理与全局限速”；[feature-index.md](../reference/feature-index.md) |
| 改任务状态 / 兼容性 | [shared-knowledge.md](../reference/shared-knowledge.md)（向后兼容） | `models/task.py`、`core/task_manager.py`、[pipeline_products.md](../../pipeline_products.md) |
| 改前端 / UI 文案 | [design_system.md](../../design_system.md)、[i18n.md](../reference/i18n.md) | `frontend/src/components/`、`frontend/src/i18n/` |
| 准备自验 / 提交 | [verification.md](../reference/verification.md)；[test_coverage_and_ci.md](../../test_coverage_and_ci.md) | [sonarcloud_analysis_workflow.md](../../sonarcloud_analysis_workflow.md) |
| 执行优化批次 | [optimization_roadmap.md](../../../plans/v6.0/optimization_roadmap.md) | 对应批次的验收标准、[regression_test_plan.md](../../regression_test_plan.md) 相关条目 |
| 优化调研 / 待调研点 | [optimization-research/README.md](../../../plans/optimization-research/README.md) | [optimization_roadmap.md](../../../plans/v6.0/optimization_roadmap.md) |
| 同步公开文档 | 仅在用户可见行为变化时：[api.md](../../../public/api.md)、[usage.md](../../../public/usage.md) 等相关章节 | [feature-index.md](../reference/feature-index.md) |

> 上游行为以实测文档为准；本角色的速查不替代它。改重试策略 / 错误透出 / 轮询 / 模型参数前必须先读对应章节。

## 流程

### A. 新增功能（默认）

1. **需求分析**：复述目标、范围、非目标、约束与验收标准；检查现有实现和同类功能。关键歧义先问用户，不自行扩大范围。
2. **PRD**：写到 `docs/plans/vX.Y/<主题>_PRD.md`。`vX.Y` 是计划代号，不是发布版本号。至少写清：用户问题 / 场景、范围与非目标、行为或接口契约、i18n 影响、验收标准、风险。**用户说“只做 PRD / 需求分析”到此为止。**
3. **增量设计**：写到 `docs/plans/vX.Y/system_design.md`（或该主题的 `system_design.md`），说明数据结构 / 字段、状态流转、端点 / 钩子、兼容与回退。已有设计文档则追加增量章节，不改写历史结论。
4. **实施计划**：多步骤改动补 `implementation_plan.md`，列阶段与状态；实施过程中同步状态。
5. **实现**：最小改动，复用现有模式；高风险开关默认关闭或钩子默认 `None`；新字段兼容旧任务状态；用户可见文案走 i18n；不提前改版本号。
6. **验证**：按 [verification.md](../reference/verification.md) 选最小充分集，并补 / 改测试；流水线改动跑 mock 回归，前端改动跑前端测试与构建，接口改动做 curl / 单测验证。
7. **同步文档**：仅在用户可见行为变化时更新 [api.md](../../../public/api.md) / [usage.md](../../../public/usage.md) 等；新功能 / 新场景按 [regression_test_plan.md](../../regression_test_plan.md) 追加增量条目；更新计划状态；新功能 / 新开关登记到 [feature-index.md](../reference/feature-index.md)。只同步本次触达的内容，不顺手重写旧文档。
8. **交付**：列出改动、验证命令与结果、文档更新、未完成项；需要进入下一角色时按 [角色总览](../README.md) 的交接矩阵输出交接信息。

### B. 需求分析 / 只做 PRD

只执行 A.1–A.2；产出 PRD 后停下，把需要用户拍板的问题列出来，不进入设计或实现。

### C. 架构评审

读被评审的设计 / 实现及相关的流水线、上游、兼容资料；按严重程度输出问题（阻断 / 重要 / 次要）、风险、待确认问题与建议。**不直接改代码**，除非任务同时要求修复。

### D. 执行优化批次

读 [optimization_roadmap.md](../../../plans/v6.0/optimization_roadmap.md)，只做用户指定的批次；每项按该文档的验收标准自验，更新路线图状态 / 实施记录，并按需在回归计划追加条目。未指定批次时先确认，不批量顺手做。

### E. 优化调研

按 [optimization-research/README.md](../../../plans/optimization-research/README.md) 的索引与方法评估价值、可行性和风险；结论存档到待调研区。**价值存疑的新点子先存档**；只有转为可执行时才移回 [optimization_roadmap.md](../../../plans/v6.0/optimization_roadmap.md)。本阶段不写业务代码。

## 红旗

- 把计划代号当成发布版本号，或自行改 `APP_VERSION` / 打 tag。
- 需求 / 方案未落地就写代码；或用户只要 PRD 却继续实现。
- 改上游逻辑不读实测文档；改用户可见文案不走 i18n；改前端不构建 `static/`。
- 未跑验证就宣称完成；测试失败时通过删测试 / 放宽断言变绿。
- 顺手重构、改无关文件或把历史功能一起重写。

## 交接

- → **回归验证**：用户要求大回归，或改动需要更新回归条目时；携带改动文件、影响场景、已跑自验、新增回归条目。
- → **发版**：仅当用户明确要求发版并确认版本类型 / 版本号；携带本版变更清单与可公开的新增内容素材。
- → **Issue 处理**：实现的是 Issue 请求时，提供不含内部实现细节的对外摘要，由 Issue 角色回复。
