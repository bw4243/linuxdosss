# CloakBrowser Validation Hardening PRD

## Goal

Validate and harden the already-wired CloakBrowser browser backend before relying on it as a default runtime backend.

## Background

The browser abstraction already exists. Main entry points call `create_browser_page`, and both SeleniumBase and CloakBrowser backend modules are present. The old migration task is no longer accurate because this is not a from-zero migration.

Known evidence before this task:

- Browser abstraction tests pass when invoked with `PYTHONPATH=.`
- The same tests fail during collection without that environment override because root-level browser modules are not importable.
- Live linux.do validation through CloakBrowser has not been approved or proven.

## Requirements

1. Browser backend tests must run from the repo root without a manual `PYTHONPATH=.` prefix.
2. Local smoke coverage must prove `browser_factory`, `selenium_backend`, and `cloakbrowser_backend` can be imported without launching a live browser.
3. The default backend policy must be recorded in task research before any default behavior change.
4. Until live validation is explicitly approved and completed, operator-facing guidance must treat CloakBrowser readiness as guarded rather than proven.
5. Live linux.do validation must not run unless the user explicitly approves it in the conversation.
6. SeleniumBase fallback must remain available.
7. The task must leave no committed browser profiles, screenshots, SQLite runtime databases, or downloaded browser artifacts.

## Non-Goals

- Do not remove SeleniumBase fallback.
- Do not expand Watch, AI comment, or CDKey behavior.
- Do not perform live linux.do browser automation without explicit approval.
- Do not solve unrelated package structure or broad import cleanup.

## Acceptance Criteria

1. `pytest tests/test_browser_protocol.py tests/test_selenium_backend.py tests/test_cookie_codec.py tests/test_auth_state_store.py tests/test_legacy_state_migrator.py tests/test_cloakbrowser_backend.py -q` passes without setting `PYTHONPATH`.
2. A non-live import smoke test exists and passes for the browser factory and both backend modules.
3. A research artifact records the default backend decision and rollback guidance.
4. If live validation is not approved, the final task state records the gate explicitly and does not claim CloakBrowser is fully live-validated.
5. Trellis validation passes for this task.

## Validation Commands

```bash
pytest tests/test_browser_protocol.py tests/test_selenium_backend.py tests/test_cookie_codec.py tests/test_auth_state_store.py tests/test_legacy_state_migrator.py tests/test_cloakbrowser_backend.py -q
pytest tests/test_browser_import_smoke.py -q
python3 ./.trellis/scripts/task.py validate 06-08-cloakbrowser-validation-hardening
git status --short
```
