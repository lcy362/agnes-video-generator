# 项目 AI 操作指引：角色总览

> 入口：[AGENTS.md](../../../AGENTS.md)。本文件是角色认领、拆分、交接与文档维护的总览；具体执行读对应角色文档。
> 本目录只服务“修改本项目”。用户操作类任务（安装 / 创作 / 交付 / 排障）走外部 skill `agnes-video`，见 [agent-operations.zh.md](../../public/agent-operations.zh.md)。

## 一、角色清单

只收录**已有独立流程**的角色。每个角色文档只包含本角色需要的最小执行清单，细节链接到权威文档。

| 角色 | 角色文档 | 认领信号 | 主要交付物 | 核心边界 |
|---|---|---|---|---|
| 开发 | [roles/development.md](roles/development.md) | 新增功能、需求分析、只做 PRD、架构评审、执行优化批次、优化调研、改业务代码 | PRD / 增量设计、实现、验证证据、文档更新 | 不自行发版；只做部分阶段时停在对应交付物；不顺手重构 |
| Bug 修复 | [roles/bugfix.md](roles/bugfix.md) | 修复 Bug、已确认的应用缺陷、失败测试 | 根因、最小修复、回归测试、验证证据 | 不把上游故障 / 使用问题当应用 Bug；改上游相关先读实测行为；不顺手重构 |
| Issue 处理 | [roles/issue.md](roles/issue.md) | 处理 Issue、看下新的 issue、处理 GitHub 问题、Discussions | 回复 / 关闭、归档记录、FAQ 更新、向代码角色转交 | 只写结论与操作，不向用户讲代码内部机制；回复语言与用户一致并标注实施的 Agent；Discussions 一律不删 |
| 回归验证 | [roles/regression.md](roles/regression.md) | 执行大版本回归、回归验证 | 三份回归报告 + 结论摘要 | 回归不改代码；i18n 前置不通过不开始；只创建一轮任务 |
| 发版 | [roles/release.md](roles/release.md) | 发版、发布、release（用户给出或确认版本类型 / 版本号） | release notes、tag、CI 结果、master 合回校验 | 用户明确触发 + 人工审核更新日志后才可升版 / 打 tag；不得跳过合回 master |
| 部署与验证 | [roles/deploy-verify.md](roles/deploy-verify.md) | 部署项目、初始化环境、验证项目、跑一下检查 | 可运行环境、四层验证结果、环境说明 | 默认只监听 `127.0.0.1`；本角色不改业务代码，确认是应用缺陷后切换角色 |

**暂不设角色**：PR 评审、独立文档 / SEO 运营、安全响应、数据分析等目前没有独立成文流程。遇到这类任务先向用户说明缺口；需要时先补流程，再按第五节建角色。

## 二、如何认领与拆分

1. **看交付物**：用户要的是代码 / 文档方案（开发）、缺陷修复（Bug 修复）、对外回复与归档（Issue 处理）、回归报告（回归验证）、发布产物（发版），还是可运行环境与验证结果（部署与验证）。
2. **匹配信号**：用上表或 [AGENTS.md](../../../AGENTS.md) 的路由表认领**入口角色**；用户没有明说角色也照此判断。
3. **判断是否拆分**：列出完成目标还需要的其他角色交付物，按依赖顺序排成链。每切换一次角色，先读新角色文档，再输出交接信息。
4. **停在正确位置**：用户只要求部分阶段时，完成该阶段即停；不要自行推进到发版。
5. **缺口处理**：没有匹配角色、或流程文档缺失时，说明缺口并请用户确认，不硬套、不编造流程。

常见拆分：

- “处理 GitHub issue #N” → **Issue 处理**。分析后若确认是应用 Bug → **Bug 修复** → 回到 **Issue 处理** 回复、归档（已发版则写明版本）。
- “实现这个需求” → **开发**。需要发版时等用户明确触发 → **发版**；用户另说“执行大版本回归”才进入 **回归验证**。
- “修复这个 Bug 并发布小版本” → **Bug 修复** → **发版**（版本类型 / 版本号由用户确认）；是否先跑回归按用户要求或回归计划判断。
- “执行大版本回归” → **回归验证**。报告中的问题先交用户确认，再切换 **Bug 修复 / 开发**；回归阶段不改代码。
- “部署项目 / 跑一下检查” → **部署与验证**。确认是应用 Bug 时切换 **Bug 修复**。

> 同一 Agent 顺序完成多个角色是正常的；交接是上下文检查点，不要求拆成多个 Agent。若使用子 Agent，给它的第一手资料应是角色文档路径，而不是整份 AGENTS 或整套 docs。

## 三、交接矩阵

| 上游 → 下游 | 触发条件 | 必须携带 | 下游完成标准 |
|---|---|---|---|
| Issue 处理 → Bug 修复 | 已确认是应用 Bug，且需要改代码 | Issue 编号 / 链接、现象与复现、诊断数据、用户界面语言、归档表当前状态 | 根因、最小修复、回归测试、验证证据、可回给 Issue 角色的对外摘要 |
| Issue 处理 → 开发 | 确认是功能请求 / 优化建议，且用户同意实施 | Issue 链接、用户需求与约束、是否涉及 PRD、用户界面语言 | 方案 / 实现 / 文档；完成后回给 Issue 角色用于回复 |
| 开发 / Bug 修复 → 回归验证 | 用户要求大回归，或变更按回归计划需要新增条目 | 变更文件、影响场景、已跑自验、新增 / 修改的回归条目 | 三份报告与结论；问题只记录不改代码 |
| 开发 / Bug 修复 / Issue 处理 → 发版 | **用户显式要求发版并确认版本类型 / 版本号** | 本版变更清单、可公开的新增内容素材、测试 / 文档状态 | release notes 经人工确认、tag 已推送、CI 结果、master 合回校验 |
| 回归验证 → Bug 修复 / 开发 | 报告中的失败已由用户确认需要修复 | 报告路径、场景 ID、失败详情、已执行 / 未执行项 | 修复 + 该场景复验；不得声称“回归通过”直到重跑 / 续传通过 |
| 部署与验证 → Bug 修复 | 验证失败且确认是应用缺陷 | 环境、启动方式、命令、实际输出 / 日志、已排除的配置 / 网络因素 | 修复与复验结果 |

**交接信息格式**（写在进度更新或最终回复里即可，通常 3–5 行）：

```text
角色：Bug 修复（由 Issue 处理拆分）
已完成：根因 / 修复 / 涉及文件
验证：执行了什么、结果如何
交接：→ Issue 处理（请回复 #123 并归档）
待确认：需要用户决定的事项（没有则写“无”）
```

## 四、共享门槛（按需读）

| 门槛 | 什么时候读 | 文档 |
|---|---|---|
| 验证 | 任何代码改动、部署、回归、发版自验 | [reference/verification.md](reference/verification.md) |
| 多语言 | 新增 / 修改用户可见文案、语言包、后端消息 | [reference/i18n.md](reference/i18n.md) |
| 共享知识 | 改日志 / 错误处理 / 重试 / 限速 / 轮询 / 兼容性 / 音视频 / 字幕 / 字体 / GA | [reference/shared-knowledge.md](reference/shared-knowledge.md) |
| 项目定位 | 首次进入，或需要找模块 / 常见改动位置 | [reference/project-map.md](reference/project-map.md) |
| 功能索引 | 需要找某个功能 / 开关 / 版本方案文档 | [reference/feature-index.md](reference/feature-index.md) |

全局硬规则（英文 commit、i18n、前端构建、密钥、发版权限等）在 [AGENTS.md](../../../AGENTS.md) 第三节，所有角色共同遵守。

## 五、文档地图与维护

```text
AGENTS.md                              入口：路由 + 全局硬规则 + 按需查什么
docs/dev/ai/
├── README.md                          本文件：角色清单、拆分、交接、维护
├── roles/
│   ├── development.md                 开发
│   ├── bugfix.md                      Bug 修复
│   ├── issue.md                       Issue 处理
│   ├── regression.md                  回归验证
│   ├── release.md                     发版
│   └── deploy-verify.md               部署与验证
└── reference/
    ├── project-map.md                 项目定位 / 技术栈 / 目录 / 常见改动定位
    ├── verification.md                自验矩阵 / 四层验证
    ├── i18n.md                        多语言规范
    ├── shared-knowledge.md            共享知识（原 AGENTS §六）
    └── feature-index.md               功能 / 版本 / 开关索引（原 AGENTS 头部清单）
```

**单一真相**：

- 角色文档只放“认领条件、必读 / 按需、步骤、交付、禁区、交接”；不复述权威流程细节。
- 流程权威文档保持原位：Issue → [issue_handling_process.md](../../dev/issue_handling_process.md)；回归 → [regression_test_plan.md](../../dev/regression_test_plan.md)；发版 → [release_process.md](../../dev/release_process.md)；流水线产物 → [pipeline_products.md](../../dev/pipeline_products.md)；上游实测 → [agnes_video_upstream_behavior.md](../../dev/agnes_video_upstream_behavior.md)。本目录的角色文档链接它们，不另建副本。
- 参考文档只放专题事实；不要把它们重新塞回 `AGENTS.md`。

**新增或修改角色**：

1. 先确认已有可执行流程（没有流程先补流程，不建空角色）。
2. 按模板写 `roles/<name>.md`：何时认领 / 不适用；职责与边界；输入与必读；流程；验证与交付；交接；红旗。建议控制在 200 行内，超出部分放到权威文档。
3. 同步三处：`AGENTS.md` 路由表、本文件第一节角色清单、第三节交接矩阵。
4. 若流程变更，更新权威文档并检查所有链接；若只是搬移内容，保留“旧位置 → 新位置”对照（见下表）。
5. 提交前检查 Markdown 链接、目录路径存在；不要留下指向已删除章节的指令性引用。

**旧 `AGENTS.md` 位置对照**（2027-01-02 重整前）：

| 旧位置 | 新位置 |
|---|---|
| 头部“配套文档”功能清单 | [reference/feature-index.md](reference/feature-index.md) |
| §〇 部署与验证 | [roles/deploy-verify.md](roles/deploy-verify.md) + [reference/verification.md](reference/verification.md) |
| §一~§三 项目定位 / 技术栈 / 目录结构 | [reference/project-map.md](reference/project-map.md) |
| §四 AI Agent 触发词 | [AGENTS.md](../../../AGENTS.md) 路由表 + 本文件第一节 |
| §五 BugFix 工作流 | [roles/bugfix.md](roles/bugfix.md) |
| §六 共享知识规范 | [reference/shared-knowledge.md](reference/shared-knowledge.md) |
| §七 大版本回归 | [roles/regression.md](roles/regression.md) + [regression_test_plan.md](../../dev/regression_test_plan.md) |
| §八 Release 发布工作流 | [roles/release.md](roles/release.md) + [release_process.md](../../dev/release_process.md) |
| §九 开发规范 / i18n / 铁律 | [AGENTS.md](../../../AGENTS.md) 第三节 + [reference/verification.md](reference/verification.md) + [reference/i18n.md](reference/i18n.md) |
| §十 与外部技能库边界 | [AGENTS.md](../../../AGENTS.md) 第五节 |
