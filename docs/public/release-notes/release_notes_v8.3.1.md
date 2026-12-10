# Release v8.3.1 — Provider Experience Refinements

> Release date: 2026-12-10

## Overview

v8.3.1 is a small maintenance release that polishes the model provider experience introduced in
v8.3.0. It tidies how the optional paid provider is presented, makes the settings area easier to
scan, and includes a few small reliability fixes. No API or configuration changes.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.3.1` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- No action required. Existing API keys, workspaces, task state files and unfinished tasks keep
  working.
- The frontend in `static/` was rebuilt, so source installs should hard-refresh the page once.
- Nothing changes for users who stay on the free Agnes models.

## What's New

### Features & Improvements

- **Clearer provider settings.** The settings area is easier to scan, with the optional paid
  provider grouped separately from the free tier so the default free workflow stays front and
  centre.
- **Smaller friction around model choice.** A short in-app note explains what the optional provider
  adds, shown once, with a direct path to the provider settings and the option to dismiss it.

### Bug Fixes

- A few small issues around provider state and model selection are resolved, and the bundled
  frontend artifacts are up to date.

---

**Compatibility:** no API breaks and no required configuration changes. Source, Docker and npm
installs upgrade in place; a hard refresh is recommended once because the frontend bundle changed.
