# Design: unified session / CF recovery

## Problem shape

```
[Local cookies.json] --status--> "logged_in" (field presence)
[Online probe]       --verify--> not_logged_in / challenge
[Worker profile]     --fetch--> public JSON may still work
```

Three truths, one UI.

## Target model

```text
SessionHealth
  local:
    has_auth_cookies: bool          # _t + _forum_session names present
    has_cf_clearance: bool
    sources: { api: bool, browser_file: bool, worker_profile: bool }
    api_cookie_mtime: str | null
  online:
    cf_ready: bool                  # public latest.json-like probe OK or CF cookie+no challenge
    forum_auth_ready: bool          # notifications probe OK
    category: auth_expired | challenge_required | network | ok | unknown
    detail: str
    username: str | null
    checked_at: str
  worker:
    socket_ok: bool
    profile_has_cf: bool
    profile_has_auth: bool
  actions:
    can_refresh: bool
    can_open_login: bool
```

## Architecture

```text
session/
  model.py      # dataclasses / categories
  probe.py      # online probes (reuse notifications + optional latest)
  store.py      # load/save flat cookies + meta (names only in logs)
  sync.py       # export from worker cookies / CDP / legacy profile
  recover.py    # orchestrate refresh + verify

web_admin/routers/session.py  # thin HTTP
browser_worker/session.py     # browser owner; export hook
watch_runtime                 # optional periodic health consumer
```

For incremental delivery, code may live under `web_admin/services/session_*.py` first if a top-level package is too invasive; design should keep boundaries clear.

## Data flow: one-click refresh

1. Try Worker profile cookie names/values export (via worker RPC or shared profile read if safe)
2. Else CDP export (`CDP_ENDPOINT` / known debugging port)
3. Else legacy UC profile refresh script
4. Write API cookies.json + meta
5. Run online verify probes
6. Return SessionHealth + action result

## Failure taxonomy

| category | meaning | user action |
|----------|---------|-------------|
| ok | forum_auth_ready | none |
| auth_expired | local may exist, online not_logged_in | re-login / refresh |
| challenge_required | CF block / missing cf_clearance | VNC / warmup |
| worker_unavailable | socket/timeout/DISPLAY | restart worker/Xvfb |
| network | TLS/timeouts | retry |

## Security

- Never log cookie values
- Tests use fake names only
- Export APIs return success/names/mtime only to UI

## Rollout

1. Child A: read-model + UI (no behavior change to fetch)
2. Child B: sync write-path
3. Child C: runtime automation
