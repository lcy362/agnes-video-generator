# Release v8.3.5 — In-App What's New Board for Project and Official Site Updates

> Release date: 2026-12-16

## Overview

v8.3.5 is a small feature release that adds a lightweight What's New entry to the app.
A quiet link in the "More Resources" footer of the home page and the progress page opens
a compact panel with recent highlights from the project and the official website, without
auto-popups or taking over the main workflow.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.3.5` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- No action required. API keys, workspaces, task state files and unfinished tasks keep working.
- The bundled frontend in `static/` was rebuilt, so source installs should hard-refresh the page once.
- What's New read state is stored only in the browser (`localStorage`); nothing is sent to the server.

## What's New

### Features & Improvements

- **What's New at a glance.** A small "What's New" entry in the More Resources footer on the home
  page and the progress page opens a compact panel with up to five recent highlights from the
  project and the official site. Each item shows a date, a Project or Website tag, a short summary
  and an optional link to details.
- **Quiet by design.** The panel never opens on its own. A tiny dot appears next to the entry only
  when there is a newer item than the last one you opened, and it clears once you open the panel.
  The panel closes with the close button, the backdrop or Escape.
- **Built for all 22 UI languages.** The entry and panel labels follow the selected interface
  language, and each update includes Chinese and English copy with automatic fallback.

---

**Compatibility:** no API breaks and no required configuration changes. Source, Docker and npm
installs upgrade in place; a hard refresh is recommended once because the frontend bundle changed.
