# Release v8.3.3 — Paid-Tier Fast Retry Guard and One Model Picker for Both Pages

> Release date: 2026-12-14

## Overview

v8.3.3 is a maintenance release for the optional paid (Infistar) video tier. Fast retry, the
high-frequency retry loop built for the free queue, is now unavailable on any paid model so a busy
queue can no longer turn into many billed generations; the paid tier also keeps its own text, image
and video model selection instead of overwriting the free one. The simple-video form gains the same
free-form model ID field the settings page already had, so both pages offer one model entry and can
no longer disagree.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.3.3` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- No action required. API keys, workspaces, task state files and unfinished tasks keep working.
- Fast retry is no longer offered for paid-tier tasks. Users who had the global "auto" option on
  keep it for free-tier tasks; paid-tier tasks simply ignore it.
- A model ID typed on either page is now stored per tier. After upgrading, the paid tier starts from
  its own saved model rather than the free tier's, so check the video model once if you run paid
  generations.

## What's New

### Features & Improvements

- **Type any model ID on the generation page.** The simple-video form now carries the same "enter a
  model ID" field as the settings page, so a model missing from the curated list no longer forces a
  detour through settings. Both pages write the same setting through the same endpoint.
- **The current model is always visible.** Both model dropdowns now always contain the current
  selection, including a model that is not in the list. Previously a model typed in settings left the
  generation page dropdown with no matching option, so it displayed blank.
- **Each tier remembers its own models.** Choosing a paid model used to overwrite the free tier's
  slot, so switching back to free kept the paid model and the free choice was lost. Text, image and
  video models are now stored per tier, and the text model follows the active tier.
- **Paid models are labelled "paid" from the first paint.** The fast-retry block in settings
  disappears as soon as a paid model is selected, before the change is saved.

### Bug Fixes

- **Fast retry could multiply paid charges.** Fast retry exists to keep re-hitting a busy free
  queue; on a per-request billed model the same loop buys a long series of generations. It is now
  unavailable whenever a task runs on the paid tier or on a paid model: the panel is hidden on the
  progress page and in the settings drawer, enabling it through the API returns an error instead of
  looping, and a task that already had it armed has that state cleared.
- **The two pages disagreed on what "paid" means.** The progress page decided from the capability
  table alone while settings also knew a paid model by name, so a failed model-list request could
  show the fast-retry panel on a paid model, or flag a free model as paid. Both pages now share one
  rule.
