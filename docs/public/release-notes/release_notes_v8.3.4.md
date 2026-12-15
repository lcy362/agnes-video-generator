# Release v8.3.4 — Empty-Storyboard Guard and Model Info in Diagnostics

> Release date: 2026-12-15

## Overview

v8.3.4 is a bug-fix release for multi-shot (creative) video tasks. A storyboard that came back
empty from the text model used to be accepted as a finished script, so the task ran to the last step
and failed with "No videos to concatenate" — a message pointing at the wrong place, and it repeated
on every retry. The script step now asks the model once more, stops there with a clear message when
the storyboard is still empty, and never reuses an empty script on resume. The diagnostic report
also gained a Models line, so a report shows which text, image and video models the task ran on.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.3.4` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- No action required. API keys, workspaces, task state files and unfinished tasks keep working.
- A task that previously failed this way: upgrade, open it and press "Retry task" — the script step
  is regenerated and the job continues from there.

## What's New

### Features & Improvements

- **Diagnostics now list the models.** The diagnostic report's key configs include a Models line
  with the text, image and video models and their provider (Agnes / Infistar), captured when the
  task was created, so reports can be triaged by model without guessing.

### Bug Fixes

- **An empty storyboard fails at the script step, not at the end.** When the text model returns no
  scenes, the script step asks once more, then stops with a localized "Script generation failed"
  message instead of running the whole pipeline and reporting "No videos to concatenate".
- **Retries recover instead of repeating.** An empty script.json is no longer treated as a completed
  script, so resume/retry regenerates the storyboard; previously scene_count 0 matched the empty
  array and the empty script was reused on every attempt.
- **Readable errors for empty video input.** Video generation and concatenation reject an empty
  scene list with a clear message instead of a bare "No videos to concatenate".
