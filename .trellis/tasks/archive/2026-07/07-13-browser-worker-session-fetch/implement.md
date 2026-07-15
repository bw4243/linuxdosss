# Implement: browser worker session fetch

## Order

1. Capture current failing categories with a local socket health call (no secrets).
2. Extend session tests first (TDD):
   - missing forum auth cookies → auth_expired
   - 403 challenge body/title → challenge_required
   - successful JSON dict returns payload
3. Implement readiness gate + safer fetch path in `browser_worker/session.py`.
4. Adjust service/client only if category plumbing needs it.
5. Run:

```bash
cd /home/oa/Develop/linuxdosss-web-admin-production
python3 -m pytest browser_worker/tests -q
```

6. Optional live probe against local worker socket for `fetch_source` latest.json; record category only.

## Validation

- unit tests green
- live probe either ok or explicit actionable category
- no cookie values in logs/tests

## Rollback

- revert session.py / tests only; keep collector enum migration if already applied
