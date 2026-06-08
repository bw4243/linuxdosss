# CDKey Monitor Runbook

## Modes

- `push_only`: detect `https://cdk.linux.do/receive/<uuid>` links and send notifications.
- `auto_claim`: detect links, send notifications, and attempt claims through the configured claim executor.

## Risk Gate

Auto-claim and manual claim require `risk_acknowledged=true`. Auto-claim also requires `enabled=true` and `mode=auto_claim`.

## Limits

- `scan_interval_minutes` controls CDKey due checks, but the current runtime
  invokes those checks from the global watch scan tick. The effective minimum
  cadence is `max(cdkey.scan_interval_minutes, watch.scan_interval_minutes)`.
- `daily_claim_limit` caps successful claims per UTC day.
- `claim_delay_seconds_min` and `claim_delay_seconds_max` pace site-side claim attempts.
- `claim_failure_cooldown_minutes` prevents tight retry loops after failed claims.

## Manual Claim Queue

Manual claims are persisted in SQLite before the background claim tick processes them. Duplicate enqueue requests for the same detection are idempotent.

The manual claim queue is drained by the background CDKey claim tick, never by the Web API request itself.

## Disable Auto-claim

Set mode to `push_only` from Web Admin CDKey settings. To stop all CDKey detection, set `enabled=false`.

## Risk-control Status

`blocked_by_risk_control` means login, captcha, Cloudflare, or rate control blocked claiming. The current claim run stops after this status.
