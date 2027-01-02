# 项目速查（按需参考）

> 只在需要了解项目定位、技术栈、目录或找改动入口时读；角色流程见 [角色总览](../README.md)。
> 结构以当前代码与本文件为准；[architecture.md](../../../public/architecture.md) 可作背景，若与代码不一致以代码为准。

## 一、项目定位

基于 Agnes AI 模型的视频生成工具（默认使用免费模型，同时支持付费档与自定义文本供应商），提供 **六种任务类型** 的一站式 Web 应用：

- **简单视频**（`simple`）：单次调用 Agnes Video API，暴露参数的结构化 UI（t2v / i2v / ti2vid / keyframes）。
- **创意长视频**（`creative`）：AI 编剧 → 分镜图生成 → 视频生成 → edge_tts 旁白配音 + 细粒度字幕叠加 → 拼接。
- **稿件长视频**（`manuscript`）：长文本 → 时间估算拆段 → AI 场景 prompt → 逐段视频生成 → 统一 TTS + 字幕 → 拼接。
- **数字人口播**（`anchor`）：数字人形象 → 循环 i2v 视频，支持 `post_stitch`（TTS 后拼接音频）与 `model`（模型自带口型音频）两种音频模式。
- **诗词视频**（`poetry`）：古诗 → LLM 拆分场景（原诗句作旁白，场景描述作视频 prompt）→ 逐句 t2v + TTS 朗诵 + 定时对齐字幕 → 拼接。
- **简单图片**（`simple_image`）：单次调用 Agnes Image API 的结构化 t2i / i2i 生成。

自 v4.0 起，创意 / 稿件 / 数字人 / 诗词四种长视频流水线统一继承 `MultiScenePipeline`（模板方法核心：`build_scenes → build_reference_images → generate_videos → audio+subtitle → composite`）；简单视频直接继承 `BasePipeline`，简单图片由续传执行器执行。UI 上的任务名称可能随版本调整（如“单镜头 / 多镜头”），代码与接口以模型中的任务类型为准。

## 二、技术栈（当前代码）

| 层 | 选型 / 入口 |
|---|---|
| 后端框架 | Python FastAPI + Pydantic v2；REST only；进度经任务状态轮询暴露，**无 WebSocket** |
| 前端 | Vue 3 + Vite + TypeScript + Tailwind；源码在 `frontend/`，构建产物提交到 `static/`；22 种 UI 语言 |
| 文本 / LLM | 可插拔文本供应商：默认 Agnes Chat `agnes-3.0-flash`；灰测 `agnes-3.1-flash`；支持自定义 OpenAI / Anthropic 兼容端点与内置合作方供应商。模型与槽位以 `core/config.py` 为准 |
| 图片模型 | 默认 `agnes-image-2.5-flash`（t2i / i2i）；i2i 可用 `AGNES_IMAGE_I2I_MODEL` 回退旧版 |
| 视频模型 | 默认 `agnes-video-2.5-flash`（免费限时）；另有付费 `agnes-video-2.5`、预览 `agnes-video-3.0-preview` 等，能力以 `core/config.py` 能力表与上游实测文档为准 |
| 模型目录 | 可用模型以 `GET /v1/models?all=true` 为准；过滤名单在 `core/config.py::DEPRECATED_MODELS` / `NON_CHAT_MODELS`；旧配置选中已下线模型会归一到默认 |
| TTS | edge_tts（免费，无需 API Key）+ 静音降级引擎；动态音色目录按项目 22 种语言分组，含跨脚本兼容性校验 |
| 字幕 | srt + moviepy；词级时间戳、细粒度 SRT、多行换行；支持阿拉伯语 khatt 渲染 |
| 视频处理 | moviepy + ffmpeg（`imageio-ffmpeg`）；拼接、音频叠加、字幕 / 水印叠加、缩放 / 帧提取 |
| 水印 | moviepy TextClip 生成 PNG + ffmpeg overlay 叠加（避免整片重编码 OOM） |
| 日志 | `logging.getLogger(__name__)`；前缀规范见 [shared-knowledge.md](shared-knowledge.md) |

> 不要从本表推断最新模型列表或参数；以 `core/config.py`、`GET /api/models` 与 [agnes_video_upstream_behavior.md](../../agnes_video_upstream_behavior.md) 为准。

## 三、目录地图

```text
agnes-video-generator/
├── server.py                         # FastAPI 入口：app 组装 + lifespan + 启动 + 兼容 re-export
├── start.sh / Dockerfile / docker-compose.yml / docker-run.sh
├── web/
│   ├── app_state.py                  # 应用级全局状态：并发控制 / active_pipelines / 生命周期
│   ├── helpers.py / deps.py          # 共享工具 / Pipeline 工厂与并发执行器
│   ├── middleware.py                 # 语言上下文、OriginGuard 等中间件
│   └── routes/                       # APIRouter：config/workspace/voice/image/video/task/
│                                     #   task_creation/utility/preview/gallery/health/preset
├── models/task.py                    # TaskType/VideoMode + BaseTaskState + 6 任务子类 + 请求/响应模型
├── core/
│   ├── config.py                     # Key / 水印 / 工作区 / 模型能力 / 默认值 / 开关
│   ├── task_manager.py               # 任务状态持久化、多态反序列化、向后兼容
│   ├── artifacts.py / path_security.py / dependency_graph.py
│   ├── i18n_backend.py               # 后端用户可见消息的多语言运行时（zh/en 基线）
│   ├── providers.py / presets.py / gallery_cache.py / async_io.py
│   ├── api/                          # agnes_chat / agnes_image / agnes_video / agnes_models
│   │                                 #   + chat_providers / providers/ / key_manager / rate_limiter
│   │                                 #   + retry_policy / error_taxonomy / fast_retry / long_task / error_collector
│   ├── audio/                        # tts / voices / tashkeel / subtitle 包
│   ├── compositor/                   # concatenator 包 / processor / watermark / ffmpeg_tool
│   ├── pipelines/                    # BasePipeline / MultiScenePipeline / 六种任务流水线 / ref_slots
│   └── screenwriter/                 # 编剧 Agent 包（story / scenes / characters / style）
├── frontend/src/                     # components / composables / i18n / api / what's new / store
├── static/                           # 前端构建产物（提交进仓库，勿手工改）
├── scripts/                          # regression_runner.py / scene_runner.py / i18n_check.py 等
├── tests/                            # 单测 + mock_regression/
└── docs/                             # plans（分版本方案）/ public（对外）/ dev（开发与流程，含 ai/）
```

**向后兼容别名模块**（重导出真实类，**非废弃空文件，勿删**）：`core/pipeline.py`、`core/image_generator.py`、`core/video_generator.py`、`core/audio/subtitle.py`、`core/compositor/concatenator.py`。

## 四、常见改动定位

| 要改什么 | 入口 |
|---|---|
| 任务类型 / 状态字段 / 请求模型 | `models/task.py` |
| 任务创建端点 | `web/routes/task_creation_routes.py`（simple / creative / manuscript / anchor / poetry）；简单图片创建 / 续传入口在 `web/routes/image_routes.py` |
| 任务操作 / 进度 / 诊断 / 续传 | `web/routes/task_routes.py` |
| 配置 / 模型能力 / 默认值 / 开关 | `core/config.py` |
| 流水线通用与各任务 | `core/pipelines/__init__.py`、`multi_scene.py`、`simple_video.py`、`creative/`、`manuscript_video.py`、`anchor_video.py`、`poetry_video.py`、`simple_image.py` |
| 上游客户端 | `core/api/agnes_chat.py`、`agnes_image.py`、`agnes_video.py`、`agnes_models.py` |
| 文本供应商 | `core/api/chat_providers.py`、`core/api/providers/` |
| 重试 / 限速 / 错误分类 / 快速重试 / 长任务 | `core/api/retry_policy.py`、`rate_limiter.py`、`error_taxonomy.py`、`fast_retry.py`、`long_task.py` |
| API Key 管理 / 401 归因 | `core/api/key_manager.py` |
| 素材 / 产物 / 续传 | `core/artifacts.py`、[pipeline_products.md](../../pipeline_products.md) |
| 前端生成面板 | `frontend/src/components/CreatePanel.vue`、`SimplePanel.vue`、`components/forms/*`、`components/shared/*` |
| 前端进度 / 重试 / 反馈 | `frontend/src/components/ProgressPage.vue`、`FastRetryPanel.vue`、`FeedbackPanel.vue`、`composables/` |
| 前端多语言 | `frontend/src/i18n/langs/*.json`、`frontend/src/i18n/index.ts`（规范见 [i18n.md](i18n.md)） |
| 后端多语言 | `core/i18n_backend.py`、`web/middleware.py`（规范见 [i18n.md](i18n.md)） |
| 单测 / mock 回归 | `tests/`、`tests/mock_regression/` |
| 回归脚本 | `scripts/regression_runner.py`、`scripts/scene_runner.py` |
| 发布 | `.github/workflows/release.yml`、[release_process.md](../../release_process.md) |
