# 自验与验证（按需参考）

> 代码角色、发版、部署、回归共用。**只读与你改动相关的一行**；最终以 CI（[.github/workflows/test.yml](../../../../.github/workflows/test.yml)）为准。角色入口见 [AGENTS.md](../../../../AGENTS.md)。

## 一、按改动类型的最小充分集

| 改动类型 | 本地至少执行 | 说明 |
|---|---|---|
| 任意 Python 文件 | `.venv/bin/python -m py_compile <改动文件>`；`ruff check core/ web/ utils/ models/ scripts/` | CI 跑全量 ruff；至少把新增 / 修改文件检查干净 |
| Python 逻辑 / 路由 / 模型 | `.venv/bin/python -m pytest tests/<相关测试> -q`；提交前尽量 `.venv/bin/python -m pytest tests/ -q` | CI 跑全量 pytest 且覆盖率下限 55%；未跑全量时在汇报里写明 |
| 流水线 / 产物 / 续传 | 上述 + `./scripts/run_mock_regression.sh` | mock 回归覆盖主要流水线，无需真实 API Key |
| 上游接口 / 重试 / 限速 / 轮询 | 先读 [agnes_video_upstream_behavior.md](../../agnes_video_upstream_behavior.md) 与 [shared-knowledge.md](shared-knowledge.md)；跑相关单测（如 `tests/test_api_retry_matrix.py`、`tests/test_poll_*.py` 等） | 不凭旧知识改重试 / 轮询 / 错误分类 |
| 前端源码 | `python scripts/i18n_check.py`；`cd frontend && npm test && npm run build`；提交 `static/` diff | CI 校验 `static/` 与 `frontend/` 源码一致 |
| 用户可见文案 | 见 [i18n.md](i18n.md)；`python scripts/i18n_check.py` + 前端构建 | 22 种语言 key 集合对齐 |
| 配置 / API 端点 | `py_compile` + 相关 pytest；服务可用时做 curl 冒烟 | 记录状态码与实际响应 |
| 部署 / 验证 | 见本文件第二节；角色步骤见 [deploy-verify.md](../roles/deploy-verify.md) | 四层验证 |
| 全量回归 | 见 [regression.md](../roles/regression.md) 与 [regression_test_plan.md](../../regression_test_plan.md) | 独立角色执行，不改代码 |
| 发版 | 见 [release.md](../roles/release.md) 与 [release_process.md](../../release_process.md) | 人工审核 + tag + CI + 合回 master |

常用前端命令（来自 [CONTRIBUTING.md](../../../../CONTRIBUTING.md)）：

```bash
python scripts/i18n_check.py
cd frontend && npm test && npm run build
```

## 二、四层部署验证

部署方式、启动参数与 API Key 配置见 [deploy-verify.md](../roles/deploy-verify.md) 与 [getting-started.md](../../../public/getting-started.md)。

```bash
# 1. 基础连通性
curl -s -o /dev/null -w "%{http_code}" http://localhost:8765/          # 期望 200
curl -s http://localhost:8765/api/config    | python3 -m json.tool     # ok: true
curl -s http://localhost:8765/api/voices    | python3 -m json.tool     # 22 语言分组音色
curl -s http://localhost:8765/api/tasks     | python3 -m json.tool     # ok: true

# 2. 静态分析（py_compile 改动文件 + 关键模块导入）
.venv/bin/python -m py_compile <改动文件>
.venv/bin/python -c "from core.api.agnes_video import AgnesVideoAPI; print('OK')"
.venv/bin/python -c "from core.api.agnes_image import AgnesImageAPI; print('OK')"
.venv/bin/python -c "from core.api.agnes_chat import AgnesChatAPI; print('OK')"
.venv/bin/python -c "from core.audio.tts import EdgeTTSEngine, SilentTTSEngine; print('OK')"
.venv/bin/python -c "from models.task import parse_task_state; print('OK')"

# 3. 任务创建（参数校验）
curl -X POST http://localhost:8765/api/tasks/simple -H "Content-Type: application/json" \
  -d '{"prompt": "一只猫在花园里追蝴蝶", "mode": "t2v", "duration": 5}'
curl -X POST http://localhost:8765/api/tasks/creative -H "Content-Type: application/json" \
  -d '{"idea": "太空探险故事", "video_width": 768, "video_height": 1152}'
curl -X POST http://localhost:8765/api/tasks/manuscript -H "Content-Type: application/json" \
  -d '{"manuscript_text": "这是第一段测试文本。这是第二段测试文本。"}'

# 4. 单测（至少相关测试；CI 跑全量并检查覆盖率 ≥ 55%）
.venv/bin/python -m pytest tests/ -q
```

> 任务创建会真实触达上游（消耗配额 / 可能排队）。验证前先确认用户环境允许，避免重复创建；只做参数校验时优先用不触发真实生成的方式（如 TestClient / 单测），否则说明影响。

## 三、汇报时必须带上

- 改动文件与行为变化。
- 实际执行的验证命令与结果（通过 / 失败 / 未执行及原因）。
- 未跑全量测试、未覆盖场景、已知风险。
- 如仍有失败：具体错误、是否可恢复、下一步需要谁处理。
