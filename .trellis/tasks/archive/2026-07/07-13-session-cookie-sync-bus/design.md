# Design: cookie sync bus

## Module

`web_admin/services/session_sync.py` (or `ai_comment_core/session_sync.py` if shared)

```python
class SyncResult:
    success: bool
    source: str  # worker|cdp|legacy|none
    cookie_names: list[str]
    has_auth: bool
    has_cf: bool
    message: str
```

## Worker export options

A. Read Chromium cookie DB names+values from profile path (careful locking)
B. Add worker RPC `export_cookies` returning name/value for linux.do only over unix socket

Prefer B if worker already owns profile lock; A as fallback when worker down.

## Refresh orchestration

```
sync() -> write cookies -> probe notifications -> return SyncResult+online
```

## Safety

- unix socket only for worker
- redact values in logs
- atomic write (temp + replace)
