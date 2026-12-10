# Release v8.3.0 — The Infistar Partnership: First-Class Models, One Key, and Still Completely Free

> Release date: 2026-12-10

## Overview

v8.3.0 is a milestone release: **Agnes Video Generator and Infistar (无限星河AI) are officially
partnering**. For a long time, many of you have asked whether the tool could generate videos with
models such as **Jimeng (Dreamina), Kling, Vidu, Doubao Seedance, Wan or MiniMax** — today that
becomes a first-class, one-click option. Through this partnership every Infistar model (video,
image and text) is available inside the tool under a single API key, and we have secured a
**project-exclusive benefit** for our users: sign up through the exclusive link and receive ¥5 in
credit. **The tool itself remains completely free and
open source (MIT), and every existing free feature — including the free Agnes models — is
unaffected in any way.** The same provider model also ships in the online workspace at
video.lichuanyang.top.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.3.0` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- **No action required.** Infistar is an *optional* provider: nothing is enabled, billed or changed
  until you add your own Infistar API key and explicitly select it for a model type.
- Existing Agnes keys, workspaces, task state files and unfinished tasks keep working exactly as
  before. A legacy global "tier" setting (if present) is migrated once, at first start, into
  per-type provider selections.
- The frontend in `static/` was rebuilt, so source installs should hard-refresh the page once.
- Agnes' own paid model (Video 2.5) stays in the Agnes group with its existing "paid" label — it is
  not moved into the Infistar group.

## What's New

### Features & Improvements

#### Infistar is now a built-in model provider — our first official partnership

- **Why now.** Some users have asked whether they could generate with models such as Jimeng, Kling,
  Vidu or Seedance. Rather than pointing everyone at raw API docs, we partnered with **Infistar**, a
  multi-model gateway that serves those models (and many more) behind one OpenAI-compatible key —
  and we arranged a **project-exclusive benefit** for this project's users.
- **One key, first-class models.** Video: Jimeng (Dreamina), Kling, Vidu, Doubao Seedance, Tongyi
  Wan, MiniMax. Text: GPT, Claude, Gemini, DeepSeek, Qwen and more. Image: GPT Image, Seedream,
  Qwen Image. All of them work through the same task types, buttons and parameters you already
  know — switching providers changes *where the model comes from*, never *how the tool works*.
- **Project-exclusive benefit, everywhere.** Register through the exclusive link
  (<https://www.infistar.cc/register?aff=QKXYFA2A&ref_source=link>) and receive **¥5 in credit** at
  sign-up. Usage is billed by Infistar at their published prices, and failed tasks are refunded.
  The benefit is attached to **your Infistar account, not to this tool**: use the same key in any
  other client, script, editor or workflow — coding assistants, chat front-ends, other video
  tools — and the same credit and pricing apply.
- **One-click, per model type.** In Settings → Provider management, Infistar appears next to Agnes
  as a built-in provider. Text, image and video each choose their provider independently, so you
  can keep narration on the free tier and put only video on a stronger model. Each type offers a
  curated dropdown **and** free-text entry for any model ID from the Infistar catalogue.
- **Paid is always labelled, free is always free.** Any model type switched to Infistar shows a
  "paid" badge plus a clear billing notice (billed by Infistar at their list price; this tool
  collects nothing and adds no markup). A one-click **"switch everything back to free"** button
  returns all three types to Agnes in one action. Agnes Video Generator remains completely free and
  open source — no subscription, no credits, no per-second billing from us — and the free Agnes
  models keep working whether or not you ever touch Infistar.

#### The online workspace gets the same two-tier model choice

- The browser workspace (video.lichuanyang.top) now carries the identical provider model: the free
  Agnes key panel stays exactly where it was, while Infistar lives in a collapsed **"Advanced:
  connect Infistar (paid)"** section so first-time users are never blocked by it.
- A new **"Currently active models"** panel shows, for text / image / video, the model that will
  actually run — with its provider and free/paid state — and updates the moment you change
  anything.
- Infistar model selections support both the curated dropdown and manual model-ID entry, matching
  the downloadable version.

### Refactoring & Optimizations

- **Providers are now a first-class, per-type concept.** Built-in providers (Agnes, Infistar) are
  cleanly separated from user-defined text providers; keys, base URLs and model catalogues resolve
  per model type, so a paid video task can never borrow a free-tier key (or the other way round).
- **Tasks remember where they were submitted.** Each video task now binds the gateway base URL and
  polling endpoint style at submit time and reuses them for polling and download — changing
  provider settings mid-run can no longer redirect an in-flight task to the wrong gateway.
- **Legacy configuration migrates itself.** A previous global "tier" setting is expanded once into
  per-type provider selections at first start, so upgraded installs keep behaving predictably.

### Bug Fixes

- Web workspace: changing an Infistar model now actually takes effect — configuration writes
  broadcast change events, and Infistar model IDs no longer fall back to the Agnes capability
  table (which made the UI keep showing Agnes defaults).
- Downloadable version: Agnes' own paid video model keeps its "paid" label inside the Agnes group
  instead of losing it; manual-entry hints now follow the provider actually selected.
- Packaging: frontend build artifacts and the website's partner banner are committed again, fixing
  a blank UI after a clean checkout and a missing sponsor image on deployed sites.

---

**Compatibility:** no API breaks and no required configuration changes. Infistar is strictly
opt-in: without an Infistar key the tool behaves exactly as v8.2.5. Source, Docker and npm installs
upgrade in place; a hard refresh is recommended once because the frontend bundle changed.
