# 角色：发版

> 认领信号：用户明确说“发版 / 发布 / release”，并给出或确认版本类型 / 版本号。**其他角色不得顺手触发发版。**
> 权威流程：[release_process.md](../../release_process.md)（本角色需完整执行该文档；下面是执行清单与红旗，冲突时以权威文档为准）。

## 职责与边界

- **交付物**：符合规范的 release notes、已推送的版本 tag、CI 发布结果、合回 master 的校验结果。
- **前置条件**：用户明确版本类型或版本号；release notes **经用户人工审核通过**后才能升版 / 打 tag / 推送。
- **边界**：不自行决定版本号；不在未审核时打 tag；不跳过合回 master；不写对用户无作用的内容（文档整理、纯 SEO / 引流、镜像同步、小型重构）；release notes 全文英文。

## 开始前先读

1. [release_process.md](../../release_process.md) 全文（版本规则、文档结构、红线、发布流程、分支模型）。
2. 本文件。
3. 需要自验时：[verification.md](../reference/verification.md)；需要汇总变更时用 `git log` / 已合并的计划文档，不遍历整个 `docs/`。

## 流程

1. **确认版本**：向用户确认版本类型或具体版本号；没有明确版本不进入下一步。对应关系：小版本 `Z+1`、中版本 `Y+1`（`Z` 清零）、大版本 `X+1`（`Y/Z` 清零）、指定 `vX.Y.Z` 直接采用。**升版只由用户触发。**
2. **汇总变更**：自上个 tag 起收集可公开的新增内容（大功能更新、有开源价值的代码级优化 / 重构、集中的小 bug 修复）；按 [release_process.md](../../release_process.md) 第三节过滤红线；只写对用户有作用的内容。
3. **写 release notes**：`docs/public/release-notes/release_notes_vX.Y.Z.md`。按流程模板写（必须含 `## What's New` 锚点、Usage、Features & Improvements / Refactoring & Optimizations / Bug Fixes 等章节），**全文英文**，标题 / Overview 自包含、便于官网展示与独立检索；只做内容型 SEO。
4. **同步应用版本**：按流程更新 `core/config.py` 的 `APP_VERSION` 为本版 `vX.Y.Z`；若 README / docker-compose 等有版本号示例，一并同步（流程第 10 步）。不要提前改版本后不发布。
5. **人工审核闸门（必须）**：把 release notes（以及 What's New / 更新日志内容）展示给用户审阅；用户明确批准后才能继续。用户要求增删 / 改措辞时修改并再次确认；未批准不升版、不打 tag、不推送。
6. **自验**：按流程第 6 步执行（`py_compile` 改动文件；涉及流水线跑 `./scripts/run_mock_regression.sh`）；按需参考 [verification.md](../reference/verification.md)。确认提交信息为英文、工作区干净。
7. **打 tag 并推送**：`git tag vX.Y.Z && git push origin vX.Y.Z`（或流程当前规定的注解 tag 形式；以权威文档和仓库既有 tag 为准）。tag 触发 [release.yml](../../../../.github/workflows/release.yml)：构建镜像（GHCR / Docker Hub）、npm 发布、GitHub Release、Docker Hub overview / npm README 前置。报告实际 CI 状态，不假设成功。
8. **合回 master（强制）**：按流程第 9 步快进合并：
   ```bash
   git checkout master
   git merge --ff-only vX.Y-dev
   git push origin master
   git push gitee master
   git checkout vX.Y-dev
   git rev-list --count --left-right origin/master...origin/vX.Y-dev   # 期望 0	0
   ```
   不能快进时先查清 master 上的来源，不强行合并；合回校验不通过视为发版未完成。
9. **收尾**：向用户汇报版本、release notes 路径、tag、CI / Release 结果、master 合回校验、需要 Issue 角色回复的已修复问题（如有）。

> 分支名 `vX.Y-dev` 以当前开发分支为准（流程文档示例为 `v8.0-dev`）；执行前用 `git branch --show-current` 确认，不硬编码旧分支。

## 红旗

- 用户没给版本 / 没确认版本就升版、打 tag 或发布。
- 跳过人工审核，或未获明确批准就继续。
- release notes 缺失 / 无 `## What's New` / 非英文 / 写内部文档整理与 SEO 引流等红线内容。
- 忘记更新 `APP_VERSION`；忘记合回 master；ff-only 失败时强行 merge。
- 向用户宣称“已发布”但未检查 CI 结果或 master 校验。
- 中文 commit message；推送后工作区留有未提交改动。

## 交接

- → **Issue 处理**：已修复的问题需要回复 / 关闭时；携带版本号、修复内容、用户是否需要操作。
- → **开发**：发版后发现遗漏或缺陷时；携带版本、现象与证据（再由对应角色处理）。
