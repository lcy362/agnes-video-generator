# 角色：部署与验证

> 认领信号：部署项目、初始化环境、验证项目、跑一下检查。
> 本角色覆盖**项目部署与部署后验证**。用户要安装 / 创作 / 交付 / 排障等操作类任务时，使用外部 skill `agnes-video`（见 [AGENTS.md](../../../../AGENTS.md) 第五节与 [agent-operations.zh.md](../../../public/agent-operations.zh.md)），不在本角色内重写操作流程。

## 职责与边界

- **交付物**：可运行环境、API Key 就绪状态、四层验证结果、环境与命令说明。
- **不认领 / 不改代码**：本角色不修业务代码；确认是应用缺陷后，按交接矩阵切换 [bugfix.md](bugfix.md)。需要发版 → [release.md](release.md)。
- **安全边界**：默认只监听 `127.0.0.1`，不擅自改为 `0.0.0.0`；未经用户确认不要暴露到局域网 / 公网；不打印、不写入明文密钥。

## 先读什么

| 任务 | 必读 | 按需 |
|---|---|---|
| 部署 / 初始化 | [getting-started.md](../../../public/getting-started.md) 中与用户环境对应的部署方式 | 用户指南 [usage.md](../../../public/usage.md) |
| 启动参数 / 环境变量 / 端口 | 本文件“启动与安全默认” | `start.sh`、`Dockerfile`、`docker-compose.yml`、`.env.example` |
| 验证项目 / 跑检查 | [verification.md](../reference/verification.md) 的“四层部署验证” | [test_coverage_and_ci.md](../../test_coverage_and_ci.md) |
| API Key 配置 | 本文件“配置 API Key” | [getting-started.md](../../../public/getting-started.md) |
| 网络 / 反代 / 跨源问题 | 本文件“启动与安全默认” | [SECURITY.md](../../../../SECURITY.md) |

## 启动与安全默认

```bash
python3 --version                 # 需 3.10+
./start.sh                        # 建 venv + 装依赖 + 启动 http://localhost:8765
# 手动：python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python server.py
```

- `server.py` 默认只监听 `127.0.0.1`；需要局域网访问时由用户显式决定，使用 `HOST=0.0.0.0 ./start.sh`（Docker 镜像内已设 `HOST=0.0.0.0`；npm 启动器默认回环）。
- 无登录态；跨源写请求由 `web/middleware.py::OriginGuardMiddleware` 拦截。反代 / 分域部署用 `AGNES_ALLOWED_ORIGINS` 放行；已保存的 Key 只会发往其保存时的 Base URL。详见 [SECURITY.md](../../../../SECURITY.md)。
- 不把本地配置、日志、Key 或用户数据示例写进公开回复 / 提交。

## 配置 API Key

```bash
export AGNES_API_KEY="your-api-key"    # 方式 1：环境变量
curl -X POST http://localhost:8765/api/config \
  -H "Content-Type: application/json" \
  -d '{"api_key": "your-api-key"}'     # 方式 2：API（等价 Web UI）
```

## 流程

1. **确认部署方式**：根据用户环境从 [getting-started.md](../../../public/getting-started.md) 选择手动 / Docker / npm / Agent 辅助，只读对应小节。
2. **启动与环境检查**：执行上面的环境检查 / 启动命令（或所选部署方式文档中的命令）；记录日志与端口监听情况，不把启动失败直接归因于代码。
3. **配置 Key**：按用户已有配置选择环境变量或 `POST /api/config`；不把真实 Key 输出到终端回显、日志或提交。
4. **四层验证**：按 [verification.md](../reference/verification.md) 的“四层部署验证”执行（连通性 → 静态分析 / 导入 → 任务创建参数校验 → 单测）。验证项目时不要额外创建超出清单的任务；真实生成任务会受上游配额 / 队列影响，先说明再执行。
5. **判定与交付**：向用户汇报环境、执行的命令与结果；任何失败给出具体输出。区分配置 / 网络 / 上游问题与应用 Bug：不是代码缺陷时给出配置或环境建议；确认是应用缺陷时按交接矩阵切换 [bugfix.md](bugfix.md)，不在本角色里直接改代码。

## 红旗

- 擅自让服务监听 `0.0.0.0` 或关闭跨源保护；把 Key / Token 打到终端或日志。
- 没读用户环境对应的部署方式就混用命令。
- 验证失败就归因于代码或直接修改代码；越过角色边界。
- 创建大量验证任务 / 消耗上游配额而不说明。
- 把“服务启动了”当成“部署验证通过”。

## 交接

- → **Bug 修复**：验证失败且确认是应用缺陷时；携带环境、启动方式、命令、实际输出 / 日志、已排除的配置 / 网络因素。
- → **Issue 处理**：用户问题实际是配置 / 使用问题时，给出可供回复的结论与出路。
