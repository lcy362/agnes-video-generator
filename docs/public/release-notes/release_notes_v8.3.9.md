# Release v8.3.9 — Security Hardening for Configuration Endpoints

> Release date: 2026-12-21

## Overview

v8.3.9 is a security patch for the self-hosted application. Configuration endpoints no longer
send a stored provider key to a different base URL, state-changing requests from another origin
are rejected, and the server listens on loopback by default. There are no API or workflow changes.

## Usage

Source:

```bash
git pull
pip install -r requirements.txt
./start.sh
```

Docker users: `docker pull ghcr.io/lcy362/free-short-video:8.3.9` (then `docker compose up -d` to
recreate the container).

npm users: `npx free-short-video` or `npm install -g free-short-video`; the launcher reinstalls
dependencies when `requirements.txt` changes.

### Upgrading notes

- **Source installs now listen on `127.0.0.1` by default.** Use `HOST=0.0.0.0 ./start.sh` only if
  you deliberately need LAN access. The Docker image sets `HOST=0.0.0.0` inside the container, so
  published ports keep working; the npm launcher already defaulted to loopback.
- **Reverse proxies / split deployments:** state-changing requests are checked against the request
  origin. If your proxy rewrites `Host`, list the browser origins in `AGNES_ALLOWED_ORIGINS`
  (comma-separated).
- **Custom text providers:** changing a provider's Base URL now requires entering its API key
  again; an existing key is never moved to a new address.
- No API breaks, no configuration migration and no state changes. Existing keys, workspaces and
  unfinished tasks keep working.

## What's New

### Security

- **Stored keys stay with their endpoint.** The Infistar connection test and the text-provider
  save endpoint no longer reuse a stored key for a different `base_url`. Probe failures return
  only the status code; the upstream response body is logged server-side instead of being echoed
  to the caller.
- **Cross-origin writes are blocked.** State-changing requests from another origin are rejected
  with HTTP 403 based on `Origin`, `Sec-Fetch-Site` and `Referer`. Non-browser clients and
  same-origin requests are unaffected.
- **Loopback by default.** The server binds `127.0.0.1` unless `HOST` is set explicitly, reducing
  accidental LAN exposure of an application that intentionally has no login.

Thanks to 0xGenesi for the detailed report and reproduction.

---

**Compatibility:** no API breaks, no configuration changes and no state migration. Source, Docker
and npm installs upgrade in place.
