# Design: SessionHealth API + UI

## API options

Prefer additive:

- `GET /session/health` → full SessionHealth
- keep `/session/status` for backward compat (map from health.local)
- keep `/session/verify` updating online fields

## UI mapping

| Badge | Source |
|-------|--------|
| 本地 API Cookie | local.sources.api + has_auth |
| CF | online.cf_ready or local.has_cf with note |
| 论坛登录（在线） | online.forum_auth_ready |
| Worker | worker.socket_ok / profile flags |

Primary CTA area driven by `online.category` and `worker.socket_ok`.

## Tests

- health with only local cookies
- health when verify not_logged_in
- UI shows “本地残留 / 在线失效” recovery
