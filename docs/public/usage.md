# 📖 Usage

## 1. Configure API Key

Enter your free [Agnes AI](https://platform.agnes-ai.com) API key at the top of the page and save it. Or set it via environment variable:

```bash
export AGNES_API_KEY="your-api-key"
```

## 1b. Optional paid tier — Infistar

The tool ships with **two model tiers**. The default is the **free Agnes tier**; nothing below changes how the free tier works.

| Tier | What it is | Cost |
|---|---|---|
| **Free · Agnes** (default) | The built-in free models. No payment, no credit card. | Free |
| **Paid · Infistar** | A third-party multi-model gateway ([sign up via our exclusive link](https://www.infistar.cc/register?aff=QKXYFA2A&ref_source=link)) that also serves Claude, GPT, Gemini, Grok, DeepSeek, Kling, Vidu, Jimeng and more. You bring **your own Infistar API key**. | Billed by Infistar per usage |

**Both tiers work exactly the same way** — same task types, same buttons, same parameters. Switching only changes where the models come from.

### Switching

1. Open **Settings → Provider management → Infistar**.
2. Paste your Infistar API key, pick the text / image / video models (any model ID from their catalogue works), then click **Test connection** (a read-only `GET /v1/models` call — it costs nothing).
3. Save, then click the **Paid · Infistar** card to switch.

Every task card and the progress header shows which tier the task is running on, so you can always tell where a result came from. Switching back to the free tier is one click, and it never requires a key.

> **Infistar is a third-party paid service.** Your key is stored locally only, is never sent to any server of ours, and is never sent to the Agnes endpoints (and vice versa). The free tier, the free download and every free feature are unaffected.

> 📘 **Full walkthrough & model picks**: [Infistar Paid Tier: Setup Walkthrough & Model Picks](https://video.lichuanyang.top/en/guides/infistar-paid-models) ([Wiki version](https://github.com/lcy362/agnes-video-generator/wiki/Infistar-Paid-Models)) — the ¥5 sign-up credit, key setup, connection test and per-type model choices, with reference prices for 8 partner-curated models (the infistar.cc model pages are authoritative).

## 2. Choose a Video Mode

### Single-shot clip (formerly Simple Video)

Quick single-clip generation. **Only the prompt is required** — everything else is preset
(free `Video 2.5 Flash` / text-to-video / 5s / 16:9 / 720P), so one click is enough:

| Field | Description |
|-------|-------------|
| Prompt | Required. Fill this and click Generate to use the one-click preset |
| Preset summary | Shows the effective model, mode, duration and aspect ratio; click *Customize* to expand |
| Model | Free/paid is labelled in the dropdown. Paid models are listed after free ones and require a second confirmation |
| Generation Mode | Text-to-video / First-last frame / Image & audio reference (Agnes 2.5 modes) |
| Duration | 4 / 5 / 6 / 8 / 10 / 12 s |
| Aspect Ratio | 21:9 landscape / 16:9 landscape / 4:3 landscape / 1:1 square / 3:4 portrait / 9:16 portrait (default 16:9; 9:16 has an upstream rotation defect on 2.5 Flash) |
| Resolution | 720P (fixed on Flash); paid 2.5 also supports 1080P / 1K / 2K |
| Reference Images | Reference mode: up to 5 (Flash) / 8 (2.5); refer to them as `<Picture 1>`, `<Picture 2>`… |
| First / Last Frame | Keyframe mode: at least one of first/last frame |
| Reference Audio | Reference mode: public http(s) audio URLs, up to 3 clips; refer to them as `<Audio 1>` |

### Multi-shot story (formerly Creative Video)

AI-driven multi-scene storytelling:

| Field | Description | Required |
|-------|-------------|----------|
| Idea | Describe your AI video concept | Yes |
| User Requirements | Scene count, duration, and other constraints | - |
| Visual Style | Cinematic realism, anime, cyberpunk, etc. | - |
| Chaining Mode | keyframes (recommended) / ti2vid / none | - |
| Narration | Enable/disable TTS narration, choose voice and speed | - |
| Subtitle Style | Font, color, size, position, stroke, background | - |
| Reference Image | Optional character reference for visual consistency | - |
| End Frames | Custom or auto-generated per-scene end frames | - |

### Manuscript Video

Long-form text to narrated video:

| Field | Description | Required |
|-------|-------------|----------|
| Manuscript Text | Paste your full article, script, or narration | Yes |
| Resolution | Portrait / Landscape / Square | - |
| Narration | Voice role and speech rate | - |
| Subtitle Style | Full subtitle customization | - |

> **Note**: Segment duration is auto-calculated based on text length (~4 chars/sec, 5–12s per segment) — no manual setting needed.

### Digital Anchor

| Field | Description | Required |
|-------|-------------|----------|
| Anchor Script | Enter the text the anchor will say | Yes |
| Anchor Image | AI-generated or upload custom reference image | - |
| Resolution | Portrait / Landscape / Square | - |
| Narration | Voice role and speech rate | - |
| Subtitle Style | Full subtitle customization | - |

## 3. Click "Start Generating"

The progress panel shows real-time generation status for each step. For Multi-shot story: Init → Image Analysis → Story → Script → Narration → Character Reference → End Frame Prompts → End Frame Generation → Video Generation → Audio & Subtitles → Concatenation.

## 4. Checkpoint Resume & Task Management

If the server is interrupted, restart it and find the incomplete task in the "Task List" tab. Click "Resume" to continue from the last checkpoint. Running tasks can also be stopped and resumed later.

## 5. Busy queues, fast retry and long task mode (v8.2.0)

When the free video queue is saturated, submissions are rejected with HTTP 503 `video_queue_full` before a job is created — nothing is consumed. The retry panel on the progress page offers two switches:

- **Fast retry** — submit at a higher frequency for a few minutes; rounds can chain automatically after a configurable gap (default 5 minutes).
- **Long task mode** — replace the fixed retry-count cap with a cumulative busy-queue wait budget (60 minutes by default, 5–480), shared by all segments of a multi-shot task.
- **Fatal errors fail fast** — invalid keys, rejected parameters, missing endpoints and moderation blocks stop immediately with a specific reason instead of burning the retry budget.

Task-level overrides come from the progress page; global defaults use `AGNES_LONG_TASK_ENABLED`, `AGNES_LONG_TASK_MINUTES`, `AGNES_FAST_RETRY_PER_MINUTE` and `AGNES_FAST_RETRY_MINUTES`.

## 6. Manual Mode (v6.0)

> Full guide: [`manual_mode_guide.md`](./manual_mode_guide.md)

Manual mode pauses the pipeline at checkpoints so you can review or refine artifacts before continuing:

```
scenes → references → videos → audio → subtitle → final
```

- **Create**: choose "✋ Manual" at the top of the create panel and tick the pause points (defaults pre-filled per task type).
- **Switch anytime**: the "切回自动 / 切为手动" toggle on the task card. Auto→Manual suspends at the next safe point; Manual→Auto clears pause points and runs to completion immediately.
- **Three ways to handle artifacts** at a paused checkpoint:
  - 🤖 **AI Modify**: type a request, the system rewrites the artifact (text via chat / image via i2i / video via ffmpeg command).
  - ✏️ **Edit yourself**: copy the artifact path, edit locally, then click "I've modified, continue".
  - 🤝 **External Agent**: copy `cd <dir> && traework` (or another local agent, e.g. opencode) + prompt template, process, then confirm.
- **Change anything**: artifacts **and** task params (resolution / voice / duration / scene count) can be edited while paused. The system previews which artifacts will be deleted & re-run vs kept before you confirm (dependency graph).
- Not supported: simple / simple-image types (read-only artifact list after completion).

## ⚠️ Important Notes

This project is in early stage — corner cases may not be fully handled. Recommended workflow:

1. Fill in your idea on the page and submit an AI video task
2. Watch the **console logs** (the terminal running `server.py`) and be patient
3. All key operations are logged for easy debugging

### Upstream limits you should know (v7.0–v8.2)

- **Free queue saturation**: Agnes can reject submissions for 10+ minutes with `video_queue_full`. The app keeps retrying on a dedicated busy track and shows the cause in the progress panel. Nothing is consumed by a rejected submit. Since v8.2.0 you can use **fast retry** (with automatic chained rounds) or **long task mode** (a cumulative wait budget instead of a fixed retry cap) instead of only retrying off-peak — see §5.
- **~15-minute inference hard cut-off**: if upstream aborts a job, the failure message contains the upstream wording (e.g. `inference not finished after 15 minutes (code=500)`) — waiting longer will not produce a video.
- **Video 2.5 Flash portrait (9:16) rotation defect**: upstream returns sideways frames for this one combination. The UI warns you when you pick it; use `16:9` / `3:4`, or opt into automatic correction with `AGNES_FIX_V25_PORTRAIT_ROTATION=1`.
- **Model capabilities ship with releases**: a model listed in the dropdown but marked `⚠` is not adapted by your current version — upgrade to use it. The running version is shown in the page footer.

### Log Reference

All important operations are logged to the server console:

| Prefix | Module |
|--------|--------|
| `[Startup]` | Server startup, stale task reset |
| `[Workspace]` / `[Concurrency]` | Workspace switch & concurrent-task limits |
| `[Resume]` / `[Stop]` | Task resume/stop |
| `[Pipeline]` / `[Simple]` / `[Manuscript]` | Pipeline step execution |
| `[TTS]` / `[Subtitle]` | Audio and subtitle generation |
| `[Compositor]` | Video concatenation and processing |
| `[AgnesImage]` / `[AgnesVideo]` / `[AgnesChat]` | AI API calls |
| `[UpstreamRotate]` | 2.5-series portrait rotation correction (opt-in, v7.0) |
| `[KeyRotation]` | Swapping API keys on HTTP 429 |
| `[RateLimiter]` | Global rate limiter |
| `[TaskManager]` | Task state persistence |
| `[Screenwriter]` | Screenwriter Agent |

### Output Directory

All AI video task artifacts are stored under `.working_dir/{timestamp}_{task_id}/`:

```
.working_dir/{timestamp}_{task_id}/
├── task_state.json              # Task state (required for checkpoint resume)
├── final_video.mp4              # Final video with narration + subtitles
├── story.txt                    # AI-generated story (creative mode)
├── script.json                  # Scene script (JSON format)
├── narration.mp3                # Combined TTS narration audio
├── narration.srt                # Combined subtitle file
├── scene_0/
│   ├── video.mp4                # Scene 0 AI video
│   ├── end_frame.png            # Scene 0 end frame
│   └── task.json                # Video generation task ID
├── scene_1/
│   └── ...
└── scene_2/
    └── ...
```
