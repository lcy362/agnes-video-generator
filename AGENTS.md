# AGENTS.md — Agnes Video Generator

> 面向**修改本仓库**（代码、文档、流程）的 AI Agent；当前为维护模式。
> 本文件是唯一入口：**先认领角色，再只读角色文档列出的最小资料集**。不要通读 `docs/`，不要一次性加载全部流程文档。
> 用户操作类任务（安装、创作、交付、排障）走外部 skill `agnes-video`，权威说明见 [agent-operations.zh.md](docs/public/agent-operations.zh.md)；本文件只管“改项目”。

## 一、先认领角色

| 任务信号（用户说法或任务特征） | 角色 | 先读（只读这一份） |
|---|---|---|
| 新增功能、需求分析、只做 PRD、架构评审、执行优化批次、优化调研；修改业务代码 | **开发** | [development.md](docs/dev/ai/roles/development.md) |
| 修复 Bug、报错复现、测试失败且已确认是应用缺陷 | **Bug 修复** | [bugfix.md](docs/dev/ai/roles/bugfix.md) |
| 处理 Issue、看下新的 issue、处理 GitHub 问题、Discussions | **Issue 处理** | [issue.md](docs/dev/ai/roles/issue.md) |
| 执行大版本回归、回归验证 | **回归验证** | [regression.md](docs/dev/ai/roles/regression.md) |
| 发版、发布、release（用户必须给出或确认版本类型 / 版本号） | **发版** | [release.md](docs/dev/ai/roles/release.md) |
| 部署项目、初始化环境、验证项目、跑一下检查 | **部署与验证** | [deploy-verify.md](docs/dev/ai/roles/deploy-verify.md) |

**角色认领与拆分规则：**

1. 根据**交付物**认领入口角色，用户没点名角色也要自行判断。开始执行时用 1–2 句说明：当前角色、是否拆分、下一步。
2. 任务跨角色时按依赖顺序拆分，例如：`Issue 处理 → Bug 修复 → Issue 处理（回复/归档）`、`开发 → 回归验证 → 发版`。**每切换一个角色，才加载该角色文档**，并先输出交接信息（格式与矩阵见 [docs/dev/ai/README.md](docs/dev/ai/README.md)）。
3. **发版**只能由用户显式发起并确认版本类型 / 版本号；开发、Bug 修复、Issue 处理不得顺手打 tag 或升版。**回归验证**只记录问题、不改代码。**Issue 回复**不向用户讲代码内部机制。
4. 用户只要部分阶段（如“只做 PRD”“架构评审”）时，在该角色内停在对应交付物，不继续实现。
5. 任务不匹配任何角色，或需要尚无流程的角色（如 PR 评审、独立文档 / SEO 运营）：先说明缺口并向用户确认；不硬套角色、不自行发明流程。
6. 多角色可由本 Agent 顺序完成；若派给子 Agent，必须给它**角色文档路径、任务范围、期望交付物**，并要求先读角色文档。

## 二、渐进式披露读取协议

1. 只读本文件 → 当前角色文档。
2. 角色文档分“必读 / 按需”；按当前改动点选择参考，带着问题用 `grep` / `file_search` 定位章节，不整篇预读。
3. 角色文档只做路由与执行清单，权威细节在它链接的文档里；冲突时以权威文档为准，并在本次改动中修正过时链接。
4. 完成标准：验证证据 + 交付物 + 交接信息（或说明未完成项），缺一不算完成。

## 三、全局硬规则（所有角色）

- **Commit message 必须英文**（Conventional Commits 前缀，如 `fix(api): ...`）；中文 commit 禁止，违反视为未完成，`--amend` 改正后方可推送。
- **所有用户可见文案走 i18n**，禁止硬编码中文；22 种语言文件的 key 集合都要对齐，`python scripts/i18n_check.py` 必须返回 0；改 `frontend/` 后必须 `cd frontend && npm run build` 并提交 `static/` 产物。细则见 [i18n.md](docs/dev/ai/reference/i18n.md)。
- **不泄露密钥 / 隐私**。密钥只发往保存时的 Base URL；日志不落明文 Key；排查、截图、提交前检查敏感信息。安全边界见 [shared-knowledge.md](docs/dev/ai/reference/shared-knowledge.md)。
- **不擅自升版 / 打 tag / 发布**（只由“发版”角色在用户确认后执行）；不弱化测试来变绿；不顺手重构或修改无关文件；不删除向后兼容别名模块。
- **先验证再汇报**：Python 改动至少 `py_compile` + 相关单测；涉及流水线跑 `./scripts/run_mock_regression.sh`；涉及 UI 跑前端构建；涉及上游接口 / 重试 / 轮询先读上游实测文档。完整矩阵见 [verification.md](docs/dev/ai/reference/verification.md)。
- **编码基线**：Python 用 Google 风格 docstring、类型注解，IO 用 async/await；前端 Vue 3 + TS + ES6+；所有文件 UTF-8。
- **文档随改动同步**：用户可见行为变化才改公开文档；新功能 / 场景同步回归计划与计划状态；本入口仅放路由与全局规则，细节放对应角色 / 参考文档（维护规则见 [docs/dev/ai/README.md](docs/dev/ai/README.md)）。

## 四、按需查什么（不要预读）

| 想知道 / 要改什么 | 读 |
|---|---|
| 项目是什么、六种任务、技术栈、目录、常见改动定位 | [project-map.md](docs/dev/ai/reference/project-map.md) |
| 自验命令、四层验证、按改动类型该跑什么 | [verification.md](docs/dev/ai/reference/verification.md) |
| 日志前缀、错误处理 / 限速 / 重试、401、轮询、GA、兼容性、音视频 / 字幕 / 字体 | [shared-knowledge.md](docs/dev/ai/reference/shared-knowledge.md) |
| 多语言规范 | [i18n.md](docs/dev/ai/reference/i18n.md) |
| 功能 / 版本 / 开关的文档入口（索引） | [feature-index.md](docs/dev/ai/reference/feature-index.md) |
| 流水线产物、状态与续传（权威） | [pipeline_products.md](docs/dev/pipeline_products.md) |
| 上游接口实测行为、重试 / 轮询 / 模型参数（改相关逻辑前必读） | [agnes_video_upstream_behavior.md](docs/dev/agnes_video_upstream_behavior.md) |
| 前端视觉体系（改 UI 前必读） | [design_system.md](docs/dev/design_system.md) |
| 测试覆盖、CI、Sonar | [test_coverage_and_ci.md](docs/dev/test_coverage_and_ci.md) · [sonarcloud_analysis_workflow.md](docs/dev/sonarcloud_analysis_workflow.md) |
| 角色总览、拆分 / 交接、文档维护 | [docs/dev/ai/README.md](docs/dev/ai/README.md) |

> 专项流程的权威文档：Issue → [issue_handling_process.md](docs/dev/issue_handling_process.md)；回归 → [regression_test_plan.md](docs/dev/regression_test_plan.md)；发版 → [release_process.md](docs/dev/release_process.md)。先读角色文档，由它告诉你读哪几节。

## 五、本文件与外部技能库边界

- 本文件与 `docs/dev/ai/` 面向“修改本项目”；操作类任务使用外部 skill `agnes-video`（安装 / 创作 / 交付 / 排查 / 修复一条闭环），不把技能库当项目依赖。
- 技能库地址：https://github.com/lcy362/agnes-video-generator-skills ；权威说明：[agent-operations.zh.md](docs/public/agent-operations.zh.md)。改动任一文档时保持口径一致，不出现两份真相。
- 文档版本（最近整理）：2027-01-02 · 项目版本以 `core/config.py::APP_VERSION` 为准（发版时更新）。

---
