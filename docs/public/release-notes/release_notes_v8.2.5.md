# Release v8.2.5 — Safer Text Provider API Key Handling

> Release date: 2026-12-08

## Overview

v8.2.5 is a small maintenance release focused on API key security for text model providers. The text-provider test endpoint now refuses to send a stored API key to a different base URL, closing a path that could leak the saved credential when testing an edited provider. Docker, npm and source installs are unaffected in how they run; no configuration change is required.

## Acknowledgement

Thanks to Peter Wilfahrt for responsibly reporting this issue.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.2.5` (then `docker compose up -d` to recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls dependencies when `requirements.txt` changes.

### Upgrading notes

- No action required. Nothing to reinstall, no configuration to edit, no task state or checkpoint to reset.
- Saved text providers keep working. The test button now uses the stored key only with the stored base URL; enter a new key when intentionally testing a different endpoint.
- Existing failed tasks can resume; this fix only affects new text-provider connection tests.

## What's New

### Bug Fixes

- **Stored text-provider keys are no longer sent to arbitrary endpoints.** When testing a saved provider without entering a new key, the app now requires the submitted base URL to match the saved one. Mismatched requests return a generic failure without contacting the supplied endpoint, preventing the stored key from leaving its configured provider.

---

**Compatibility:** no API or configuration changes. Task state files and checkpoints are unaffected, and unfinished tasks can resume.
