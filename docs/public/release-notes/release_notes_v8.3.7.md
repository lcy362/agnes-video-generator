# Release v8.3.7 — Minor Model Selection and Configuration Polish

> Release date: 2026-12-18

## Overview

v8.3.7 is a small maintenance release with minor refinements to the model selection and
provider configuration experience, refreshed bundled frontend assets, and routine project
documentation updates.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.3.7` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- No action required. API keys, workspaces, task state files and unfinished tasks keep working.
- The bundled frontend in `static/` was rebuilt, so source installs should hard-refresh the page once.

## What's New

### Features & Improvements

- **Minor interface refinements.** Small layout and wording adjustments on the model selection and
  provider configuration screens make the available options easier to review.
- **Refreshed bundled frontend.** The bundled web interface was rebuilt and the 22-language text
  resources were kept in sync across the updated screens.

### Bug Fixes

- **General polish.** Routine interface and documentation refinements with no API or workflow changes.

---

**Compatibility:** no API breaks, no configuration changes and no state migration. Source, Docker
and npm installs upgrade in place; a hard refresh is recommended once because the frontend bundle changed.
