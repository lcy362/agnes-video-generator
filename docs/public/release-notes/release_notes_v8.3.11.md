# Release v8.3.11 — Safer API Key Storage and Mixed-Provider Routing

> Release date: 2026-12-26

## Overview

Agnes Video Generator v8.3.11 moves saved API keys and settings outside the source checkout by
default. It also fixes request routing for users who combine Agnes and Infistar for text, image
and video generation.

## Usage

**Before upgrading:** If your project has a legacy `.agnes_config/` directory, make a private
backup outside the project before starting the new version. The migration removes old logs and
backups along with the original directory after verifying the active files. If the destination
already contains different settings, those settings take precedence and the old directory stays
in place. For separate source installations, set `AGNES_CONFIG_DIR` to a different directory
for each installation.

### Source

```bash
git pull --ff-only
./start.sh
```

The startup script installs Python dependencies. Open `http://localhost:8765` to review your settings.

### Docker

```bash
docker pull ghcr.io/lcy362/free-short-video:8.3.11
docker compose up -d
```

Use the updated Compose file or set your image tag to `8.3.11`. Keep your existing mounts for
`/app/.agnes_config` and `/app/.working_dir` when recreating the container.

### npm

Run `npx free-short-video@8.3.11`, or install globally with `npm install -g free-short-video@8.3.11`
and start the app with `free-short-video`.

## What's New

- **Settings outside the project.** Source installs now use `~/.agnes-video/config/` by default, matching npm. Docker keeps its existing `/app/.agnes_config` volume.
- **Automatic migration.** On startup, the app moves legacy settings, presets and cached data into an empty destination. It never overwrites an existing configuration. Once the active files match, it removes the old project directory, including logs and backups. **Back up anything you want to keep before upgrading.**
- **Agnes and Infistar routing.** Text, image and video requests now follow the selected provider even when both key fields contain the same value. Mixed setups also use an Agnes key to load the Agnes model list.
