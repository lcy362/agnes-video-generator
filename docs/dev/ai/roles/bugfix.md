# 角色：Bug 修复

> 认领信号：修复 Bug、报错复现、测试失败且已确认是应用缺陷，或由 Issue 处理确认应用 Bug 后转交。
> 本文件是执行清单；按错误类型只读对应参考，不要预读整份 `docs/`。

## 职责与边界

- **交付物**：根因、最小修复、回归测试、验证证据、可交接的摘要。
- **不认领**：Issue 回复 / 归档 → [issue.md](issue.md)；需求实现 / PRD → [development.md](development.md)；完整回归 → [regression.md](regression.md)；发版 → [release.md](release.md)。
- **不是应用 Bug 就不改代码**：上游容量 / 网络故障、模型限制、配置或使用问题，交回 Issue 角色回复或直接说明出路。
- **边界**：不顺手重构；不删除兼容别名；不改上游重试 / 轮询口径前不读实测文档；不自行升版 / 发版；不向用户输出内部代码机制（对外回复由 Issue 角色负责）。

## 先读什么（按现象选一行）

| 现象 / 改动点 | 必读 | 按需（只读相关节） |
|---|---|---|
| 所有 Bug（定位与自验） | 本文件、[verification.md](../reference/verification.md) | [project-map.md](../reference/project-map.md)（首次进入 / 找模块） |
| 401、队列满、503、超时、轮询 404、Key 绑定 | [agnes_video_upstream_behavior.md](../../agnes_video_upstream_behavior.md) | [shared-knowledge.md](../reference/shared-knowledge.md) 的“错误处理与全局限速”、401、视频轮询 |
| 流水线步骤、产物缺失、断点续传 | [pipeline_products.md](../../pipeline_products.md) | [artifact_standard.md](../../artifact_standard.md)、[shared-knowledge.md](../reference/shared-knowledge.md) |
| 音视频同步、拆段、字幕、字体 | [shared-knowledge.md](../reference/shared-knowledge.md) 对应小节 | [pipeline_products.md](../../pipeline_products.md) |
| 前端界面 / 文案 | [design_system.md](../../design_system.md)、[i18n.md](../reference/i18n.md) | [verification.md](../reference/verification.md) |
| 任务状态 / 旧数据兼容 | [shared-knowledge.md](../reference/shared-knowledge.md)（向后兼容） | `models/task.py`、`core/task_manager.py` |
| 已有诊断数据 | `GET /api/tasks/{id}/diagnostics`、工作目录 `error_logs/` | Issue 处理流程的根因分类（应用 / 外部 / 使用问题） |

## 流程

1. **复现与取证**：读清现象，用 `grep` / `file_search` 定位相关文件；尽量通过 API / `curl` / 单测复现，记录期望与实际、输入、日志、任务 id、诊断数据。无法复现时说明缺少什么证据并请求补充，不凭猜测下结论。
2. **判定根因类别**：区分应用 Bug、上游 / 外部故障、使用 / 配置问题。不是应用缺陷时不要打补丁；交回 Issue 角色按对应口径回复，或在当前对话说明原因与可行出路。
3. **定位根因并最小修复**：修原因不修表象；保持 API、任务状态字段与旧数据兼容；高风险行为用默认关闭的开关 / 默认 `None` 的钩子；用户可见文案走 i18n；若涉及上游重试、错误分类、轮询或模型参数，先读 [agnes_video_upstream_behavior.md](../../agnes_video_upstream_behavior.md) 与 [shared-knowledge.md](../reference/shared-knowledge.md) 对应内容。
4. **补回归测试并验证**：优先加一个能复现原问题的单测 / 集成测试；按 [verification.md](../reference/verification.md) 执行受影响的最小充分集（`py_compile`、相关 pytest、流水线 mock 回归、前端测试与构建、ruff），必要时 curl 验证受影响端点。用户可见行为或场景覆盖有缺口时，按 [regression_test_plan.md](../../regression_test_plan.md) 追加回归条目。
5. **同步已知事实**：若修复改变或补充了上游实测行为 / 兼容口径，更新 [agnes_video_upstream_behavior.md](../../agnes_video_upstream_behavior.md) 或 [shared-knowledge.md](../reference/shared-knowledge.md)；只改受影响段落。FAQ 由 Issue 角色按流程沉淀。
6. **汇报与交接**：向用户说明根因、修复方案、涉及文件、验证命令与结果、残余风险。若任务源自 Issue：给 Issue 角色一份**不含代码内部细节**的对外摘要（修复版本 / 是否需要用户操作 / 验证结论），并交回归档表当前状态，由 Issue 角色回复、归档。

> 用户只要定位 / 分析、暂不要求修复时，交付根因、证据与建议即可，不改代码。

## 红旗

- 没有复现或证据就改代码；把上游故障、配置问题修成“应用 Bug”。
- 只压表象、不修根因；顺手重构或改无关模块。
- 改重试 / 轮询 / 错误分类前没读实测文档。
- 改 UI 文案不走 i18n；改前端不构建 `static/`；改状态字段破坏旧任务。
- 未跑验证就宣称修复；弱化测试；自行升版 / 打 tag。

## 交接

- → **Issue 处理**：修复完成或确认不是应用 Bug 时；携带对外摘要与验证结论（不夹带内部实现细节）。
- → **回归验证**：仅当用户要求完整回归时；携带改动文件、影响场景、已跑自验与新增回归条目。
- → **发版**：仅当用户明确要求发版并确认版本时；携带变更清单与发布素材。
