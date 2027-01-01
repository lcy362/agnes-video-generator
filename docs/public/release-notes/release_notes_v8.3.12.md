# Release v8.3.12 — Agnes 3.1 Flash (Grey Release) in the Text Model Picker

> Release date: 2027-01-01

## Overview

v8.3.12 is a small model-catalog update. `agnes-3.1-flash` is now available in the
text model picker and marked as a grey release, while `agnes-3.0-flash` remains the
default.

## Usage

### Source

```bash
git pull
pip install -r requirements.txt
./start.sh
```

### Docker

```bash
docker pull ghcr.io/lcy362/free-short-video:8.3.12
docker compose up -d
```

Use the updated Compose file or set your image tag to `8.3.12`.

### npm

Run `npx free-short-video@8.3.12`, or install globally with
`npm install -g free-short-video@8.3.12`.

## What's New

- **Agnes 3.1 Flash selectable as a grey-release text model.** The text model picker in Settings now lists `agnes-3.1-flash` with a grey-release label, even when the model catalog does not return it yet. `agnes-3.0-flash` stays the default. The model is available only to accounts included in Agnes's grey rollout; other accounts receive `404 model_not_found` if they call it.
