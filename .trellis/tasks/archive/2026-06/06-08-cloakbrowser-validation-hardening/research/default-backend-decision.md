# Default Backend Decision

## Date

2026-06-08

## Compared Sources

- `browser_factory.py`
- `README.md`
- `docs/superpowers/specs/2026-05-24-cloakbrowser-migration-design.md`

## Findings

- `browser_factory.py` currently defaults `BROWSER_BACKEND` to `cloakbrowser`.
- `README.md` currently describes CloakBrowser as the default backend.
- `docs/superpowers/specs/2026-05-24-cloakbrowser-migration-design.md` contains an older sample that defaulted to `seleniumbase`; that sample is superseded by the implemented code and the active validation-hardening plan.
- Local non-live tests exist, but live linux.do validation through CloakBrowser has not been approved or proven.

## Decision

Use a `guarded` readiness policy until live validation is explicitly approved and completed:

- Keep the current code default unchanged during this task.
- Keep CloakBrowser available for validation.
- Document that production operators should explicitly run SeleniumBase fallback until live CloakBrowser validation has passed.

## Rollback / Guarded Run Command

```bash
BROWSER_BACKEND=seleniumbase python linux_do_gui.py
```

## Reasoning

Changing the default back to SeleniumBase would be a runtime behavior change without new failure evidence. Keeping the default while clearly documenting the guarded production command preserves the current implementation and gives operators an explicit safe fallback while live validation remains gated.
