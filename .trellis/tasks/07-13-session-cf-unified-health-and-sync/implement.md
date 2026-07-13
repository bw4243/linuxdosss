# Parent implement checklist

1. Plan & review artifacts for all children (this step).
2. Start child A `session-health-model-ui`.
3. Start child B `session-cookie-sync-bus` after A contracts stable.
4. Start child C `session-auto-recovery-runtime` after B export works.
5. Parent integration:
   - status page shows local vs online vs worker
   - refresh updates API cookies when source has session
   - verify/recovery categories stable
   - tests green in production tree
6. Sync changed files to main repo paths when applicable.
7. Do not commit unless user asks.

## Validation matrix

| Check | Command / action |
|-------|------------------|
| Session API tests | `pytest web_admin/tests/test_session.py -q` |
| Frontend page tests | vitest SessionStatusPage (if deps present) |
| Live probe | notifications + latest without printing secrets |
| Sync dry-run | export names from worker/profile to temp cookies |
