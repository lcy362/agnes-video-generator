# Security Policy

Agnes Video Generator is a **self-hosted** application. It is designed to run on the
same machine as the person using it, and it does not ship with user accounts or a login.
This page explains how to report a problem and how to deploy it without exposing your
API keys or generated files.

## Supported versions

Security fixes are applied to the latest release and the current development branch
(`v8.0-dev`). Older releases are not maintained; upgrade before reporting an issue that
may already be fixed.

## Reporting a vulnerability

Please **do not open a public issue with exploit details**. Use GitHub's private
vulnerability reporting instead:

1. Open <https://github.com/lcy362/agnes-video-generator/security/advisories/new>.
2. Describe the impact, the affected version/commit, and the steps to reproduce.
3. If possible, include a minimal proof of concept with placeholder credentials.

We will acknowledge the report, confirm the scope, and coordinate a fix and disclosure
date with you. Credit will be given in the release notes unless you ask to stay anonymous.

## Deployment model and defaults

- **Local-only by default.** Starting with the release that includes this policy, source
  installs and the npm launcher listen on `127.0.0.1:8765`. (v8.3.8 and earlier bound
  `0.0.0.0`; if you run one of those, set `HOST=127.0.0.1` or firewall the port.) The
  Docker image listens on `0.0.0.0` *inside the container* so the published port works,
  but publishing it is your choice.
- **No authentication.** Anyone who can reach the port can use the app, change settings,
  and spend the configured API-key quota. Only expose it on a network you trust, or put
  it behind a reverse proxy that adds authentication and TLS.
- **API keys are stored locally** in the user-level hidden directory
  `~/.agnes-video/config/config.json` (override with `AGNES_CONFIG_DIR`; the Docker image
  uses its mounted `/app/.agnes_config`), created with owner-only permissions. They are not
  uploaded anywhere except to the provider endpoints you configure. Back up and share that
  directory accordingly. On first start, a legacy project-local `.agnes_config/` is migrated
  and its logs/backups are removed.
- **Cross-site requests are blocked.** State-changing requests from another origin are
  rejected (HTTP 403). If you run a reverse proxy that rewrites `Host`, list the browser
  origins in `AGNES_ALLOWED_ORIGINS` (comma-separated).
- **Stored keys stay with their endpoint.** A key saved for one Base URL is never sent to
  a different Base URL; changing the address requires entering the key again.

## Hardening checklist

- Keep the default `127.0.0.1` bind unless you need LAN access; if you do, set
  `HOST=0.0.0.0` deliberately and firewall the port.
- Prefer a reverse proxy with authentication and HTTPS for any non-local deployment.
- Never commit `.env`, `config.json`, `.agnes_config/`, or generated workspaces. Prefer
  defining keys through the Web UI (stored outside the project) instead of a project `.env`.
- Review `/api/config/keys` after importing an old configuration; remove keys you no
  longer use.

## Out of scope

- Reports that require an attacker to already have local shell access or the config file.
- Denial of service caused by the intentionally unauthenticated, single-user design when
  the port is exposed to the public internet without a proxy.
- Vulnerabilities in third-party providers or models called through the app.
