# 🎬 Agnes Video Generator — 完全免费的 AI 视频生成工具

[![English](https://img.shields.io/badge/EN-English-blue)](README.md)
[![GitHub Stars](https://img.shields.io/github/stars/lcy362/agnes-video-generator?style=social)](https://github.com/lcy362/agnes-video-generator)
[![License](https://img.shields.io/github/license/lcy362/agnes-video-generator)](https://github.com/lcy362/agnes-video-generator/blob/HEAD/LICENSE)
[![Python](https://img.shields.io/badge/python-3.10+-blue)](https://www.python.org/)
[![Website](https://img.shields.io/badge/website-video.lichuanyang.top-8A2BE2)](https://video.lichuanyang.top)
[![Docker Hub](https://img.shields.io/docker/pulls/lcy362/free-short-video?label=docker%20pulls)](https://hub.docker.com/r/lcy362/free-short-video)
[![npm](https://img.shields.io/npm/v/free-short-video?label=npm)](https://www.npmjs.com/package/free-short-video)
[![Sonar Quality Gate](https://img.shields.io/sonar/quality_gate/lcy362_agnes-video-generator?server=https%3A%2F%2Fsonarcloud.io&style=for-the-badge)](https://sonarcloud.io/project/overview?id=lcy362_agnes-video-generator)
[![Sonar Coverage](https://img.shields.io/sonar/coverage/lcy362_agnes-video-generator?server=https%3A%2F%2Fsonarcloud.io&style=for-the-badge)](https://sonarcloud.io/project/overview?id=lcy362_agnes-video-generator)

<p align="center">
  <img src="images/home-zh.png" alt="Agnes Video Generator — 免费 AI 视频生成工具（中文界面）" width="720">
</p>

<!--
schema.org 结构化数据，供搜索引擎与 AI 引擎索引。GitHub 不会执行该脚本，但源码中的 JSON-LD 可被爬取 README 的引擎读取。
-->
<!--
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "SoftwareApplication",
  "name": "Agnes Video Generator",
  "alternateName": ["免费 AI 视频生成器", "免费 AI 短视频工具"],
  "applicationCategory": "MultimediaApplication",
  "operatingSystem": "Linux, macOS, Windows",
  "description": "完全免费、开源（MIT）的 AI 视频生成工具，有两种独立、都已正式可用的方式：网页版（无需任何安装、一键使用）与下载版（功能更丰富，一条命令装好）；另有 agnes-video Agent 技能可代跑全流程。用 Agnes Video 2.5 Flash 从文字或图片生成 4–12 秒 720P 视频，也能把一句话创意变成带旁白与字幕的多场景故事。无订阅、无积分、无水印、无需显卡，只需一个免费的 Agnes AI API Key。",
  "url": "https://video.lichuanyang.top/en",
  "codeRepository": "https://github.com/lcy362/agnes-video-generator",
  "downloadUrl": "https://github.com/lcy362/agnes-video-generator",
  "softwareVersion": "8.2.1",
  "dateModified": "2026-11-23",
  "releaseNotes": "https://github.com/lcy362/agnes-video-generator/blob/master/docs/public/release-notes/release_notes_v8.2.1.md",
  "license": "https://opensource.org/licenses/MIT",
  "isAccessibleForFree": true,
  "screenshot": "https://raw.githubusercontent.com/lcy362/agnes-video-generator/master/images/home-zh.png",
  "softwareRequirements": "Python 3.10+；Docker 与 npm 安装已内置 ffmpeg",
  "keywords": "免费AI视频生成器, 免费AI视频生成工具, 免费AI短视频, AI视频生成软件, 文生视频, 图生视频, Agnes Video, Agnes Video 2.5 Flash, 无水印AI视频, 无需订阅的AI视频工具, 开源视频生成器, 自托管AI视频, 一条命令安装, 零安装网页版, Agent技能, Runway开源替代, Pika开源替代",
  "featureList": [
    "免费的文生视频与图生视频：Agnes Video 2.5 Flash（4–12 秒，720P）",
    "六种任务类型：单镜头短片、多镜头故事、稿件长视频、数字人口播、诗词视频、简单图片",
    "多镜头故事含 AI 编剧、免费 TTS 旁白与词级字幕",
    "最多 8 张参考图、首尾帧与参考音频",
    "手动模式检查点、断点续传与试验中的外部素材导入",
    "长任务模式、快速重试自动接力与不可重试错误分类",
    "22 语言界面、MIT 协议；网页版 / 下载版两种独立方式"
  ],
  "offers": {
    "@type": "Offer",
    "price": "0",
    "priceCurrency": "USD"
  },
  "author": {
    "@type": "Person",
    "@id": "https://lichuanyang.top/#author",
    "name": "SandGrid",
    "alternateName": "lcy362",
    "url": "https://lichuanyang.top/",
    "sameAs": [
      "https://github.com/lcy362",
      "https://gitee.com/sandgrid/agnes-video-generator",
      "https://video.lichuanyang.top/",
      "https://www.npmjs.com/package/free-short-video",
      "https://hub.docker.com/r/lcy362/free-short-video"
    ]
  }
}
</script>
-->

<p align="center">
  <a href="https://video.lichuanyang.top"><img alt="在官网在线试用，无需安装" src="https://img.shields.io/badge/%F0%9F%8C%90%20%E5%9C%A8%E5%AE%98%E7%BD%91%E5%9C%A8%E7%BA%BF%E8%AF%95%E7%94%A8%20%C2%B7%20%E6%97%A0%E9%9C%80%E5%AE%89%E8%A3%85-8A2BE2?style=for-the-badge&labelColor=111111"></a>
</p>

<p align="center">
  <b>官网可以在线试用，打开就能用，不用安装。</b><br>
  进入 <a href="https://video.lichuanyang.top/zh/demo?tab=simple&utm_source=github&utm_medium=referral&utm_campaign=readme&utm_content=hero_demo"><b>video.lichuanyang.top</b></a>，在浏览器里输入提示词，直接生成并导出免费 AI 视频。首次使用请先在 Agnes AI 平台领取免费 API Key。无需本站账号、显卡或安装软件。这是已上线的网页版成品，不是体验版或 Beta。<br>
  <sub><a href="https://lichuanyang.top/posts/22470/">博客文章（中文）</a> · <a href="https://lichuanyang.top/en/posts/22470/">Blog (English)</a></sub>
</p>

> **完全免费的 AI 视频生成器 / 免费 AI 短视频工具** — 基于 Agnes AI 免费模型：无订阅、无积分、无水印、无需高端显卡。用 `agnes-video-2.5-flash` 从文字或图片生成 **4–12 秒、720P 的免费 AI 短视频**，也能把一句话创意变成**带旁白配音与字幕的多镜头故事**（1–30 个镜头）。六种任务类型、断点续传、手动模式、多参考图与长任务模式，所有 AI 计算在云端完成，普通笔记本就能跑。**两种独立方式：上面的网页版（无需安装）与下载版（功能更丰富，一条命令装好）。**

## 🚀 两种独立方式 — 另有 Agent 技能

> **网页版**（打开官网即用）和**下载版**（功能更丰富，一条命令装好）都是已上线的免费成品。表中第 ③ 行的 Agent 技能是补充渠道，方便让 AI Agent 跑完全流程，不是官网上的第三个入口。

| 方式 | 是什么 | 你实际要做什么 | 链接 |
|------|--------|--------------|------|
| **① 下载版**（源产品 · 自托管完整版） | 部署在自己机器上的完整开源应用：TTS 配音、自动字幕、数字人、图生视频、关键帧、文章成片、断点续传、22 语言 Web 界面 | **自托管，但安装很简单**：`npx free-short-video` / Docker / `start.sh` 一条命令启动，之后全程图形界面操作。**不需要强动手能力，也不需要命令行经验** | [GitHub](https://github.com/lcy362/agnes-video-generator) · [安装指南](https://video.lichuanyang.top/zh/guides/getting-started?utm_source=github&utm_medium=referral&utm_campaign=readme&utm_content=getting_started) |
| **② 网页版**（在线创作台） | 浏览器内三 tab 工作台（图像 / 单镜头短片 / 多镜头故事），直接生成并导出 MP4 | **无需安装或注册本站账号**：首次使用时粘贴免费的 Agnes AI API Key。已正式上线、可直接出片，不是 Beta、不是在建项目 | [video.lichuanyang.top/zh/demo](https://video.lichuanyang.top/zh/demo?tab=simple&utm_source=github&utm_medium=referral&utm_campaign=readme&utm_content=web_demo) · [/zh/studio](https://video.lichuanyang.top/zh/studio?utm_source=github&utm_medium=referral&utm_campaign=readme&utm_content=web_studio) · [领取 Key](https://video.lichuanyang.top/zh/guides/api-key?utm_source=github&utm_medium=referral&utm_campaign=readme&utm_content=key_guide) |
| **③ `agnes-video` Agent 技能**（补充渠道） | AI Agent 跑完**全流程**：装服务、生成视频、交付成片、排查失败，还能为真正的缺陷提 PR | **一条命令装好技能**，之后只描述想要的结果，不用记命令和参数 | [技能库仓库](https://github.com/lcy362/agnes-video-generator-skills) · [Flint](https://github.com/lcy362/flint) |

国内镜像：[Gitee](https://gitee.com/sandgrid/agnes-video-generator)。Issue、PR 和 Star 仍在 GitHub。

## 🆕 最新版本 — v8.3.0（2026-12-10）

> **重点新功能：Agnes Video Generator × Infistar——更强的模型变成一键可选项，而工具依然完全免费。** 与[官网重点新功能](https://video.lichuanyang.top/zh/releases)同一口径。

有用户问过，能不能用即梦、可灵、Vidu、Seedance 这些模型来生成。于是我们与 **Infistar（无限星河AI）** 合作——一个多模型网关，用一把 OpenAI 兼容的 Key 提供这些模型（以及更多）。

- **一线模型，一个 Key**：视频（即梦、可灵、Vidu、豆包 Seedance、通义万相、MiniMax）、文本（GPT、Claude、Gemini、DeepSeek、Qwen 等）、图像（GPT Image、Seedream、Qwen Image）——全部走你熟悉的任务类型、按钮和参数。切换供应商只改变模型来自哪里，不改变工具怎么用。
- **项目专属权益**：[通过专属链接注册](https://www.infistar.cc/register?aff=QKXYFA2A&ref_source=link)即送 **¥5** 额度。这份权益绑在你的 Infistar 账户上，不属于本工具——同一把 Key 用在任何其他客户端、脚本或工作流里，享受同样的额度与价格。
- **按类型一键切换**：文本、图像、视频各自独立选供应商，可以全部保持免费、只把视频交给更强的模型。每类既有精选下拉，也能直接填任意模型 ID；「一键切回免费档」可一次把三类全部退回。
- **免费依然免费**：Agnes Video Generator 完全免费且开源（MIT）——无订阅、无积分、不按秒计费——免费 Agnes 模型无论你是否使用 Infistar 都照常工作。付费类型始终带角标与计费说明；费用由 Infistar 直接收取，本工具不加价。
- **网页版同步**：在线工作台采用同一套供应商模型，免费 Key 面板位置不变，Infistar 收在折叠的高级区里，首次使用的用户不会被挡住。

完整清单：**[v8.3.0 发版说明](docs/public/release-notes/release_notes_v8.3.0.md)** · [全部发版说明](docs/public/release-notes/)。

## 🤖 或者，让 AI Agent 来操作

装上**一个 skill**，之后只描述想要的结果。`agnes-video` 会自己装服务、出片、交付文件并排查失败——**你不必 clone 本仓库**，这个 skill 也是独立的，不只是本项目的附属。它同样是**最省钱的起点**：无订阅、无积分包、无按秒计费、不用显卡，只需要一个免费 API key。

```bash
git clone https://github.com/lcy362/agnes-video-generator-skills.git
npx flint-skills-hub     # Sources → 添加刚 clone 的目录（flint 会读它的 skills/ 子目录）
```

[**flint**](https://github.com/lcy362/flint) 是一个本地优先的开源技能管理器：通过 symlink 或复制把这个 skill 投放到任意 Agent 目录（Claude Code、Cursor、Codex、TRAE 等），无云端、无账号、无上报。它只认本地源、**不会替你联网拉取**，所以你要登记的就是刚 clone 下来的这个目录。

**或者手动拷贝**——不用 flint 也行，代价是每个项目、每上一个新 Agent 都要再来一次：

```bash
cp -R agnes-video-generator-skills/skills/agnes-video <项目>/.agents/skills/   # 任何读 .agents/skills 的 Agent 都能用
```

**服务也由 skill 装。** 它会跑 `scripts/bootstrap.py install`，把服务装进 `~/.agnes-video`（可用 `AGNES_HOME` 覆盖），在同一处维护自己的 virtualenv，在 `localhost:8765` 启动，并且第二次使用不重复安装。配置、工作区、成片与日志都在这同一个数据根目录里。

**然后，交代结果** —— 不用命令、不用参数：

> "做一条关于旅行者号的创意长视频，要旁白和字幕。"

> "我的任务 `4de1bcd26fda` 失败了——查清原因，并告诉我值不值得修。"

> "拿我那个已完成的任务，把分镜提示词优化一下，然后只重跑受影响的部分。"

一条闭环、五个阶段，而且始终在同一个 skill 里，前后不丢上下文：

| 阶段 | 具体做什么 |
|------|------------|
| 安装 | 把服务装进 `~/.agnes-video`，并通过真实端点验证可用 |
| 创作 | 选流水线，安全接收 Key，提交任务，汇报进度 |
| 交付 | 把文件复制到 `$AGNES_HOME/outputs/<task_id>/`，报告路径、时长与分辨率 |
| 排查 | 把失败归类为配置问题、上游容量问题或真正的缺陷 |
| 修复 | 在你同意后：fork、修一个小缺陷、跑自检、提交 PR |

完整说明：**[让 AI Agent 来操作本项目](docs/public/agent-operations.zh.md)**。

## ⭐ 支持与贡献

如果你觉得这个项目有用，请给 **[GitHub 仓库](https://github.com/lcy362/agnes-video-generator)点个 Star** ⭐ —— 你的支持能让更多人发现这个免费开源的 AI 视频生成工具。

欢迎通过 [GitHub Issues](https://github.com/lcy362/agnes-video-generator/issues) 提交问题反馈或功能建议。

### 💝 支持开发者

Agnes Video Generator 完全免费且开源，**本项目绝不会提供付费计划、增值服务或订阅模式**——无论现在还是将来。

如果你觉得这个项目对你有帮助，可以通过以下方式支持它持续发展：

- **⭐ 在 GitHub 上点 Star** — 给[仓库](https://github.com/lcy362/agnes-video-generator)点个 Star，帮助更多人发现这个项目。
- **🪨 帮作者的新项目 [Flint](https://github.com/lcy362/flint) 点个 Star** —— 一个本地优先的 AI Skills（技能）管理器，配合 Claude Code / Cursor 等 Agent 使用，帮助你把经常用到的技能集中归档、打标并复用。
- **🌐 在官网关闭去广告插件** — 在 [video.lichuanyang.top](https://video.lichuanyang.top) 上关闭 AdBlock 等去广告工具，看到感兴趣的广告可以点一下。举手之劳，却是实实在在的支持。
- **📢 分享你的创作** — 将你用 Agnes Video Generator 生成的视频发布到社交媒体（抖音、YouTube、小红书等）并标注本项目。让更多人知道这个工具，更多的用户意味着更多的反馈，项目也会变得更好。

## 已公开的例子：首尾帧

首尾帧是通用模式：两张静帧，加上中间的动作。2026-12-17，Adel Khan（[@whyyadel](https://www.instagram.com/whyyadel/)）用 Agnes Video Generator 按这个做法公开了[这条 Instagram Reel](https://www.instagram.com/reel/DhC1bmqCHFz/)，内容是一条动漫打斗，并在 CapCut 里拼接。后来还有其他社区帖使用同一套做法。评论 FREE、VIDEO 或 ANIME 都不是必须步骤。产品一直免费，没有试用期。步骤和示例提示词：[首尾帧指南](https://video.lichuanyang.top/zh/guides/first-last-frame?utm_source=github&utm_medium=referral&utm_campaign=readme&utm_content=keyframe_guide)。如果从 Instagram 过来，打开[浏览器创作台](https://video.lichuanyang.top/zh/demo?tab=simple&utm_source=github&utm_medium=referral&utm_campaign=readme&utm_content=keyframe_demo)。GitHub Issue 只收故障；把提示词贴进来不会开始生成。

2026-12-21，[AlphaSignal 报道](https://alphasignal.ai/repo/agnes-video-generator-turns-text-into-free-watermark-free-720p-clips)该仓库登上 GitHub Python 热门榜。仓库是 MIT 许可。截至 2026-12-22，仓库有 1,271 个 star、428 个 fork。

## 🎥 Demo

以下 3 条来自[官网作品库](https://video.lichuanyang.top/zh/showcase?utm_source=github&utm_medium=referral&utm_campaign=readme&utm_content=showcase)最新一批（2026-11-09 发布），都是在简单视频模式下一句提示词直出，没有剪辑与合成。

### 1. 冷调走廊｜极近怼脸后拉

> 起幅是极近怼脸，镜头实拍后拉到半身，冷灰走廊配钴蓝高领毛衣，毛孔与碎发细节都保留。12 秒横版，720P。

[![冷调走廊 — 演示](https://img.shields.io/badge/%E2%96%B6%20%E5%9C%A8%E5%AE%98%E7%BD%91%E8%A7%82%E7%9C%8B-8A2BE2?style=for-the-badge)](https://video.lichuanyang.top/zh/showcase/ab-01-cold-corridor-face-closeup)

### 2. 盛唐夜樱｜古装高髻人像

> 盛唐高髻与发簪立于夜樱之下，花瓣掠过、灯笼暖光落在脸颊，镜头缓慢横移。6 秒竖版，720P。

[![盛唐夜樱 — 演示](https://img.shields.io/badge/%E2%96%B6%20%E5%9C%A8%E5%AE%98%E7%BD%91%E8%A7%82%E7%9C%8B-8A2BE2?style=for-the-badge)](https://video.lichuanyang.top/zh/showcase/ab-03-tang-dynasty-night-sakura)

### 3. 红色片场｜香水广告

> 红色片场里的香水广告：喷雾炸开，侧脸与红唇近景，缓慢推进，灯光干净利落。10 秒横版，720P。

[![红色片场 — 演示](https://img.shields.io/badge/%E2%96%B6%20%E5%9C%A8%E5%AE%98%E7%BD%91%E8%A7%82%E7%9C%8B-8A2BE2?style=for-the-badge)](https://video.lichuanyang.top/zh/showcase/ab-12-red-studio-perfume-ad)

<sub>更多作品：[video.lichuanyang.top/showcase](https://video.lichuanyang.top/zh/showcase?utm_source=github&utm_medium=referral&utm_campaign=readme&utm_content=showcase)</sub>

## 为什么选择 Agnes Video Generator？

现在做 AI 视频，门槛高得离谱。国外的 Runway、Pika 按月订阅动辄几十美元，国内的即梦、可灵免费额度一用完就按秒计费。想自己在本地跑开源模型？一张能跑视频生成的显卡轻松上万。对于大多数想尝试 AI 视频创作的人来说，这道门基本上是关着的。

我们相信 Bruce Yang 说的那句话——AI 应该是一种更平权的能力。世界级的 AI 应该属于每一个人，而不是只属于付得起账单的人。

坦白讲，Agnes 的视频模型现在还不够完美：生成的画面有时不够稳定，复杂动作偶尔会变形，免费共享队列也可能繁忙。但它**完全免费、没有按用户配额**（v8.2.0 起可用长任务模式与自动接力的快速重试应对排队），而且迭代速度很快。我们选择跟它一起成长，而不是等着一个「完美」的商业方案出现。如果你也认同这个想法，那么这个项目就是为你准备的——你只需要一个免费的 [Agnes AI](https://platform.agnes-ai.com) API Key，再从两种独立方式里任选一种：网页版在浏览器里打开即用（零安装），或下载版用一条命令装好。两种都不需要高配机器或强动手能力；另有 Agent 技能可代跑全流程。

### 对比：免费 AI 视频生成器与商业 AI 视频工具

各家套餐经常调整，具体价格以厂商当前页面为准；本项目没有付费档。

| 特性 | Agnes Video Generator（本仓库） | 常见付费工具（Runway / Pika / Sora / 可灵 …） |
|------|:---:|:---:|
| **价格** | 完全免费、MIT、无付费档 | 订阅制或积分 / 按秒计费 |
| **开源 / 自托管** | ✅ 支持 | ❌ 通常不支持 |
| **免费单段时长** | 4–12 秒、720P（`agnes-video-2.5-flash`）；多镜头故事可拼接 1–30 个镜头 | 通常单段 5–20 秒，随套餐变化 |
| **画幅比例** | 21:9 / 16:9 / 4:3 / 1:1 / 3:4 / 9:16 | 各厂商不同 |
| **文生视频 / 图生视频 / 首尾帧** | ✅ 内置 | 各厂商不同 |
| **多场景流水线、免费 TTS 旁白、词级字幕** | ✅ 内置 | 多需手动剪辑或第三方工具 |
| **数字人口播 / 诗词 / 稿件成片** | ✅ 内置 | 少见 |
| **水印** | 本应用不添加水印 | 各厂商不同，免费档常有水印 |
| **GPU** | ❌ 不需要（云端 API） | ❌ 不需要（云端 API） |
| **使用限制** | 无按用户配额；本地令牌桶约 16 次/分钟/Key；免费共享队列可能繁忙，可自动重试、快速重试或开长任务模式 | 按套餐配额 / 积分 |

## ❓ 免费 AI 视频生成器常见问题

**免费 AI 视频生成器真的免费吗？** 是的。本项目 MIT 开源，没有付费档、积分包或按秒计费。所有模型调用走 Agnes AI 的免费模型，你只需在 [Agnes AI](https://platform.agnes-ai.com) 申请一个免费 API Key。

**需要注册或绑定信用卡吗？** 网页版无需安装、注册本站账号或提供信用卡。首次使用需在 Agnes AI 平台领取免费 API Key。浏览器将 Key 保存在本机，并发给所选服务商用于验证和生成。

**免费 AI 视频生成工具支持文生视频、图生视频吗？** 支持。单镜头短片可用文字、图片、首尾帧，Flash 最多 5 张参考图（2.5 最多 8 张）以及参考音频；一键预设为 `agnes-video-2.5-flash` / 5 秒 / 16:9 / 720P。

**生成的 AI 视频有水印吗？** 本应用不添加水印，成片保存在本机。商用前请自行确认上游模型的使用条款。

**能做 YouTube Shorts / 抖音 / TikTok 的免费 AI 短视频吗？** 可以。单段选竖版画幅，或用多镜头故事 / 稿件长视频生成带旁白字幕的较长视频。注意 2.5 系列 9:16 存在上游画面躺倒缺陷，16:9 与 3:4 更安全。

**Agnes Video、Agnes AI 和这个 GitHub 仓库是什么关系？** [Agnes AI](https://platform.agnes-ai.com) 提供免费模型和 API Key；**Agnes Video** 通常指 `agnes-video-2.5-flash` 等视频模型；本仓库是基于这些模型的独立 MIT 开源应用，[`agnes-video-generator-skills`](https://github.com/lcy362/agnes-video-generator-skills) 是可选的 AI Agent 技能。搜「agnes video generator github」找到的正是项目主仓库。

**免费视频队列满了怎么办？** 共享队列饱和时会返回 HTTP 503 `video_queue_full`，不会消耗任何配额。v8.2.0 起可开启快速重试（自动接力下一轮）或长任务模式（按累计等待时长而非固定次数），确定性错误则立即失败并给出具体原因。

更多解答：[常见问题](docs/public/faq.zh.md) · [使用说明](docs/public/usage.zh.md) · [GitHub Wiki](https://github.com/lcy362/agnes-video-generator/wiki)。

## ⚙️ 配置说明

所有配置均通过环境变量设置，无需配置文件。如需一份带注释的模板，可直接复制项目自带的 `.env.example`：

```bash
cp .env.example .env    # 然后编辑其中的 AGNES_API_KEY
```

[`.env.example`](.env.example) 列出了全部支持的环境变量及其默认值：API Key、多 Key 轮询、限速参数、服务端口、模型覆盖与运维选项。

> **有多个 API Key？** 依次设置 `AGNES_API_KEY`、`AGNES_API_KEY_2`、`AGNES_API_KEY_3` …（序号必须连续）。限速配额会随 Key 数量线性放大，遇到 429 会自动轮换到下一个 Key，并发上限也随之提升。

> **队列繁忙？** 长任务模式与快速重试的默认值可用 `AGNES_LONG_TASK_ENABLED`、`AGNES_LONG_TASK_MINUTES`、`AGNES_FAST_RETRY_PER_MINUTE`、`AGNES_FAST_RETRY_MINUTES` 配置，也可在进度页按任务开启。

完整步骤见：[快速开始 → 配置 API Key](docs/public/getting-started.zh.md)。

## 📚 文档导航

- **[核心功能](docs/public/features.zh.md)** — 六种任务类型、完全免费的 Agnes 模型链、AI 旁白配音与智能字幕、多参考图、长任务模式与 22 语言 Web UI。
- **[快速开始](docs/public/getting-started.zh.md)** — 4 种部署方式：手动（`start.sh`）、Docker、npm（`npx free-short-video`）、AI Agent 辅助。
- **[使用说明](docs/public/usage.zh.md)** — 配置 API Key、选择任务类型、长任务模式 / 快速重试、断点续传，以及日志与输出目录。
- **[手动模式指南](docs/public/manual_mode_guide.md)** — 在检查点暂停、编辑产物后继续生成。
- **[AI Agent 操作指南](docs/public/agent-operations.zh.md)** — 用编程 Agent 驱动本项目：装一次独立的 `agnes-video` skill，之后交代结果即可——它自己装服务、出片、排查失败，还能为真正的缺陷提 PR。
- **[项目架构](docs/public/architecture.zh.md)** — 项目结构与技术栈。
- **[API 接口](docs/public/api.zh.md)** — 完整 REST 接口列表（进度经任务状态轮询获取，无 WebSocket）。
- **[常见问题](docs/public/faq.zh.md)** — 免费 AI 视频生成的高频疑问解答。
- **[关于与许可](docs/public/about.zh.md)** — 致谢与 MIT 开源协议。
- **[发版说明](docs/public/release-notes/)** — v8.2.0 及历次版本更新内容。
- **[GitHub Wiki](https://github.com/lcy362/agnes-video-generator/wiki)** — 22 语言指南、提示词示例与学习中心。

## 🌐 相关项目

作者的其他开源项目：

- **[Agnes Video Generator](https://github.com/lcy362/agnes-video-generator)** —— 完全免费的 AI 视频生成器（本项目）。
- **[FreeShortVideoStudio](https://github.com/lcy362/free-short-video-studio)** —— 完全在线、浏览器内运行的视频工作台。
- **[Flint](https://github.com/lcy362/flint)** —— 本地优先的 AI Skills（技能）管理器：集中归档、打标、去重，并通过 symlink/复制部署到任意 Agent 或项目目录。如果对你有帮助，欢迎点个 Star！⭐

## 🤝 赞助

<a href="https://www.infistar.cc/register?aff=QKXYFA2A&ref_source=link">
  <img src="docs/assets/infistar-banner-bilingual-1600x800.png" alt="Agnes Video Generator × Infistar — one key, up to 99% off: Claude, GPT, Gemini, Grok, DeepSeek & more" width="800">
</a>

**Agnes Video Generator × Infistar (无限星河AI)**｜低至官方 0.1 折 · Claude, GPT, Gemini, Grok, DeepSeek & more — one key, up to 99% off

- 💥 低至官方 0.1 折，省 99% / Up to 99% off (from 0.1x official pricing)
- ✅ 100% 官方纯血可验真 / Official upstreams, 100% genuine & verifiable
- ⚡ 上千线路冗余自动切换 / 1,000+ redundant routes with auto failover
- 🧩 200+ 模型、16 品牌一个 Key / 200+ models from 16 brands under one key
- 🏆 100+ 顶级开源项目推荐 / Recommended by 100+ top OSS (up to 100k+ stars)
- 🎯 一个 Key 搞定文生视频、图生视频与 TTS 旁白 / One key for text-to-video, image-to-video & TTS narration
- 🎁 Agnes Video Generator 用户[专属链接 / exclusive link](https://www.infistar.cc/register?aff=QKXYFA2A&ref_source=link) 注册直接送 ¥5 / Sign up via exclusive link for ¥5 free

> **Infistar 是第三方付费服务**：需要你自备 Infistar 的 API Key，费用由 Infistar 按其标价收取，本站不代收、不加价。**本项目、Agnes 免费档与免费下载完全不受影响**——不用 Infistar 也能正常使用全部功能，免费流程一步都不变。在设置里可以随时在「免费档 · Agnes」与「付费档 · Infistar」之间一键切换，两档的用法完全一致。

> **Infistar is a third-party paid service.** You bring your own Infistar API key and pay Infistar directly at their list price. This project, its free Agnes tier and the free download are **completely unaffected** — you never need an Infistar key to use the tool, and nothing about the free workflow changes. You can switch between the free Agnes tier and the paid Infistar tier at any time in Settings; both work exactly the same way.

> 📘 使用流程与模型推荐 / Setup guide & model picks: [官网指南 / Official guide](https://video.lichuanyang.top/zh/guides/infistar-paid-models) · [Wiki](https://github.com/lcy362/agnes-video-generator/wiki/Infistar-Paid-Models.zh) — 注册领 ¥5 体验金、配 Key、选模型的完整流程，附合作方精选模型参考价 / the full ¥5-credit signup, key setup and model-picking walkthrough with partner-curated reference prices.

---

<a href="https://mozhenzhen.com/go/agnes-video-generator">
  <img src="docs/assets/mozhenzhen-banner-zh-1600x800.png" alt="Agnes Video Generator × 模真真 — 买 AI 前先查模真真" width="800">
</a>

🐼 **合作推荐：买 AI 别花冤枉钱！怕买贵？怕假模型？怕买错套餐或被坑？花钱前先查【模真真】**
- 🏷️ **怕买贵或选错套餐？【比价 · 套餐】** 1,970+ 模型 · 49 万+ 报价，API 中转、包月 Coding 套餐按用量划算度与 163 地区官方订阅/礼品卡同台算清。
- 🛡️ **怕买到掺假、降智模型？【验真 · 口碑】** 10,900+ 中转站 · 16.7 万+ 公开验真报告 + 画鹈鹕模型实测对比，看真实口碑、查套壳降智。
- 🧭 **怕买号踩坑或不知道怎么开？【买号 · 指南】** 2,500+ 号商 · 4.9 万+ 商品（成品号/代充/席位），看清价格质保，另附主流 AI 开通与使用指南。
- 🎁 **想找免费额度或让 AI 助手直接查？【羊毛 · MCP】** 每日更新官方免费额度与公益站合集，收录 6,700+ AI 软件（含 5,400+ 开源），开放免密钥 MCP & Skill 一键接入。
- ⭐ **对用户全部免费 · 自己不卖任何 AI 服务，排名与验真只看数据** 👉 去查一查：[mozhenzhen.com](https://mozhenzhen.com/go/agnes-video-generator)

**关键词**：免费AI视频生成器, 免费AI视频生成工具, 免费AI视频生成软件, 免费AI视频生成网站, 免费AI短视频, AI视频生成无限制, 文字转视频AI, 图生视频, 无水印AI视频, Agnes Video, Agnes Video 2.5 Flash, Agnes Video Generator GitHub, 开源视频生成器, 自托管AI视频, 一条命令安装, 零安装网页版, Agent技能, 无需订阅的AI视频工具, 零成本AI视频, 自动字幕, Runway开源替代
