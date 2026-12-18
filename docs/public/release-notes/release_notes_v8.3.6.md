# Release v8.3.6 — Cleaner Error Messages When the Agnes API Rejects a Request

> Release date: 2026-12-18

## Overview

v8.3.6 is a small maintenance release for the failure panel of the video generator. When the
Agnes API rejects a request outright — an invalid API key (HTTP 401), a forbidden request
(HTTP 403), or another non-retryable status — the message no longer shows a dangling dash after
the status code, and a real upstream error code is appended as a readable suffix.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.3.6` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- No action required. API keys, workspaces, task state files and unfinished tasks keep working.
- Retry budgets, timeouts and queue behaviour are untouched; only the wording of final
  (non-retryable) error messages changed.
- If a previous failure report showed `(HTTP 401-)`, it now reads `(HTTP 401)`.

## What's New

### Bug Fixes

- **No more dangling dash in final error messages.** Rejected upstream requests used to render as
  `HTTP 401-`, because a missing upstream error code was interpolated as a literal dash. The
  status code now stands on its own, and when the upstream does return a code it is appended
  readably — for example `HTTP 403 · insufficient_user_quota`. The same wording is used in the
  failure panel, the diagnostic report and the API response.
- **Pinned by unit tests.** New tests cover the three interpolation paths so the same slip cannot
  come back through one of them.

---

**Compatibility:** no API breaks, no configuration changes and no state migration. Source, Docker
and npm installs upgrade in place.
