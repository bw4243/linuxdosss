# Design: auto recovery runtime

## Placement

`watch_runtime/session_guard.py` consumed by assembly/ticks:

```
before/after scan or on interval:
  health = probe()
  if challenge and auto_cf_enabled: enqueue_worker_warmup()
  if auth_expired: alert once per cooldown
```

## Concurrency

- single background task / lock for recover
- scan path only reads last health snapshot

## Depends on

- Child A health model (read API)
- Child B sync bus (export after warmup)
