# Release v8.3.8 — Agnes Video 3.0 Preview Support and Safer Model Checks

> Release date: 2026-12-20

## Overview

v8.3.8 adds support for **Agnes Video 3.0 Preview**, the text-to-video model that renders at
1080P, and fixes an `HTTP 400 invalid_request` failure that occurred when a text-only video model
was used by image-to-video or keyframe workflows. Unsupported generation modes are now blocked
before a task is created, and long-form pipelines fall back to text-to-video instead of failing.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.3.8` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- No action required. API keys, workspaces, task state files and unfinished tasks keep working.
- `agnes-video-3.0-preview` is offered as a **text-to-video only** model at a fixed 1080P. It is
  billed per second by the upstream provider and is available on the China site.
- Tasks created with a text-only model in keyframe mode now resume by sending a text-to-video
  request; keyframes and image references are ignored instead of failing the whole task.

## What's New

### Features & Improvements

- **Agnes Video 3.0 Preview support.** The model now appears with its real capabilities: only
  "Text to video" is selectable, resolution is fixed at 1080P, and the paid tag is shown. Polling
  includes the model name required by this endpoint, so finished videos are collected correctly.
- **Clearer model capability checks.** Simple-video creation rejects image-to-video, text-and-image
  to video, and keyframe modes for models that do not support them, with a localized message
  instead of letting the task fail later at the upstream.

### Bug Fixes

- **No more `HTTP 400 invalid_request` when a text-only model receives keyframes.** Long-form
  pipelines (creative, manuscript, digital-human and poetry) now drop keyframes and reference media
  for text-only models and continue as text-to-video, rather than aborting the whole task.

---

**Compatibility:** no API breaks, no configuration changes and no state migration. Source, Docker
and npm installs upgrade in place.
