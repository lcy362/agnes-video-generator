# Release v8.3.2 — Paid-Tier Video Parameter Fixes and Honest Free/Paid Labels

> Release date: 2026-12-14

## Overview

v8.3.2 is a maintenance release for the optional paid (Infistar) video provider. It fixes paid-tier
video submissions that were rejected because duration and resolution were forced to the free tier's
4–12s and 720P values, and it fixes the model list labelling every paid model as "Free". Nothing
changes for the free Agnes tier.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.3.2` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- No action required. API keys, workspaces, task state files and unfinished tasks keep working.
- The paid video tier no longer forces `720P`: check the duration and resolution fields against your
  model's own documentation before the first run.

## What's New

### Bug Fixes

- **Paid-tier models rejected their own parameters.** Duration and resolution were forced to the free
  tier's 4–12s / 720P enums, but paid models use their own vocabularies — 2–5 second minimums,
  480p / 768p / 1080p / 2K, or a `1920*1080` pixel string — so a valid paid run failed before a task
  was even created. Both fields are now free-form on the paid tier and passed through as entered;
  the free Agnes tier keeps its enum pickers unchanged.
- **Paid models were labelled "Free".** In the simple-video model list every paid-tier model showed
  the "Free" badge, because the badge only read the local capability table, which paid-tier models
  are not part of. The badge now follows the active provider tier, so paid models read "Paid".
- **Provider tier was not applied on first paint.** Until the settings drawer finished loading, paid
  models were still handled as free-tier models: the list read "Free", duration and resolution fell
  back to the free enums, and every paid model carried a spurious "not adapted" warning. The tier is
  now applied at startup.
- **The paid-tier hint pointed at the wrong fix.** It told users to switch to Video 2.5 Flash (a
  free-tier model) instead of explaining how the paid tier is billed; it now describes third-party
  billing.
- **No stray English "Paid" line** for models without price metadata in non-English interfaces.
