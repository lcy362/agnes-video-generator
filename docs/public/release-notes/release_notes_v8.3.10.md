# Release v8.3.10 — Infistar Paid Tier Setup Guide and Recommended Models

> Release date: 2026-12-24

## Overview

v8.3.10 is a small update for the optional Infistar paid tier. The Infistar card in Settings now
links a setup walkthrough and model guide, and the text, image and video presets lead with the
models recommended by Infistar. The free Agnes tier and the generating workflows are unchanged.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.3.10` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- No API breaks, no configuration migration and no state changes. Existing keys, workspaces,
  unfinished tasks and previously saved Infistar model choices keep working.
- New installs default to `gpt-image-2.5-flare` for images and `doubao-seedance-2.0-mini` for
  video. Both can be changed in Settings; any other model ID can still be typed in.

## What's New

### Features & Improvements

- **Infistar setup guide and model picks.** The Infistar card in Settings now links a walkthrough
  covering sign-up (new users get ¥5 trial credit), API key setup, the free read-only connection
  test, and how to pick text / image / video models — with reference prices for the recommended
  models (the infistar.cc model pages are authoritative).
  Guide: https://video.lichuanyang.top/en/guides/infistar-paid-models
- **Partner-recommended models in the presets.** The model dropdowns now lead with Infistar's
  recommended lineup: text — `deepseek-v4.1-flash`, `gemini-3.6-flash`; image —
  `gpt-image-2.5-flare`, `gpt-image-2.5-sunburst`, `gemini-3.1-flash-lite-image`; video —
  `doubao-seedance-2.0-mini`, `wan3.0-video`, `happywan`. Each list still holds five presets, and
  any other model ID can be typed in.
- **Defaults aligned with the picks.** New installs default images to `gpt-image-2.5-flare` and
  video to `doubao-seedance-2.0-mini` (native `/v1/videos` endpoint).

---

**Compatibility:** no API breaks, no configuration changes and no state migration. Source, Docker
and npm installs upgrade in place; the free Agnes tier is unaffected.