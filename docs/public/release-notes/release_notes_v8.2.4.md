# Release v8.2.4 — Easier API Key Setup and Fewer Voice-Language Failures

> Release date: 2026-12-03

## Overview

v8.2.4 is a small maintenance release that removes two common dead ends before generation. Starting
a task without an API key now opens the settings panel instead of sending a request that fails with
HTTP 400, and voices that cannot read the current interface language are disabled in the voice picker
instead of being rejected at task creation. These fixes affect video, image and long-form generation
setups; there are no API or configuration changes.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.2.4` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- No action required. Nothing to reinstall, no configuration to edit, no task state or checkpoint to
  reset.
- If you previously picked a voice yourself, that choice is kept. Only untouched default selections
  are adjusted to a compatible voice when the interface language changes.
- Existing failed tasks can resume; the fixes apply to new submissions and do not rewrite saved task
  data.

## What's New

### Bug Fixes

- **Generating without an API key no longer ends in a failed request.** The app checks the key before
  submitting and opens the settings drawer with a short explanation, keeping the form you already
  filled in. The key panel puts the free-key link first until a key is pasted, adds a brief visual
  sign-up guide, and makes the platform URL copyable.
- **Voice and language mismatches are caught in the picker.** Voices that cannot narrate the current
  interface language are greyed out and cannot be selected, with a compatible default used when that
  language changes. Previously such selections passed the UI and failed at task creation with
  HTTP 400, most often for non-Chinese and non-English interfaces.

---

**Compatibility:** no API or configuration changes. Task state files and checkpoints are unaffected,
and unfinished tasks can resume.
