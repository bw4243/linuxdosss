# Plan Source

## Source

This Trellis task implements the active Superpowers plan:

- `docs/superpowers/plans/2026-06-08-cloakbrowser-validation-hardening.md`

## Current Interpretation

The project should treat CloakBrowser as already wired but not yet live-validated. The work therefore starts with local reproducibility and non-live smoke checks. Live linux.do validation is a separate gate and requires explicit user approval.

## Existing Validation Evidence

The browser abstraction suite previously passed only with an explicit import-path override:

```text
PYTHONPATH=. pytest tests/test_browser_protocol.py tests/test_selenium_backend.py tests/test_cookie_codec.py tests/test_auth_state_store.py tests/test_legacy_state_migrator.py tests/test_cloakbrowser_backend.py -q
43 passed
```

The same suite previously failed without the override because root-level browser modules were not importable during test collection.

## Constraints

- Keep SeleniumBase fallback.
- Do not run live linux.do automation without explicit user approval.
- Do not commit generated browser state or runtime artifacts.
- Keep Watch, AI comment, and CDKey behavior out of this task.
