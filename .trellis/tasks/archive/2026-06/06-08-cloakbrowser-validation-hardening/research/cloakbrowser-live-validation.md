# CloakBrowser Live Validation

## Approval Status

Live linux.do validation has not been approved in the conversation.
An explicit approval prompt was sent, but no approval was granted.

## Result

No live browser automation was run for this task.
The task is completed in `guarded` mode without executing conditional live checks.

## Gated Checks

The following checks remain gated behind explicit user approval:

- Basic linux.do access through CloakBrowser.
- Persistent profile reuse.
- Storage-state reuse for API scraper fallback behavior.
- Headless or Xvfb behavior in the target Linux environment.

If approval is granted later, open a new live-validation task rather than reusing this guarded completion record.

## Current Evidence

Local non-live validation passed:

```text
pytest tests/test_browser_protocol.py tests/test_selenium_backend.py tests/test_cookie_codec.py tests/test_auth_state_store.py tests/test_legacy_state_migrator.py tests/test_cloakbrowser_backend.py tests/test_browser_import_smoke.py -q
46 passed
```

## Readiness Decision

`guarded`

CloakBrowser remains available and remains the current code default, but production operators should use SeleniumBase fallback until live validation has been explicitly approved and completed.

## Rollback / Guarded Run Command

```bash
BROWSER_BACKEND=seleniumbase python linux_do_gui.py
```

## Required Approval Prompt

Before running live validation, ask:

```text
是否批准我启动浏览器并访问 linux.do 来执行 CloakBrowser live 验证？
```
