# Design: browser worker session fetch reliability

## Root-cause hypotheses (ordered)

1. **Missing Discourse auth cookies** in profile → forum JSON 401/403.
2. **`context.request` path** does not share the same trust/cookie surface as page navigation.
3. **Timeouts during warmup/GPU thrash** folded into `worker_unavailable`.
4. **Warmup false positive**: page looks like linux.do but API still blocked.

## Design

### A. Cookie/session readiness gate

Before API fetch:

- inspect cookie **names** for host `linux.do`
- require `cf_clearance` for CF readiness
- if Discourse session cookies absent, return `auth_expired` with detail `browser session missing forum auth cookies`

### B. Fetch path

Preferred order:

1. Reuse warmed page / new page `goto(url)` or `page.evaluate(fetch)` for same-origin JSON.
2. Fall back to `context.request.get` only if page path unavailable.

Map statuses:

- 401/403 + challenge markers → `challenge_required`
- 401/403 without challenge + missing auth cookies → `auth_expired`
- timeout / socket → keep `worker_unavailable` at client; service-side timeouts should use a distinct detail

### C. Observability

Log only:

- status code
- failure category
- cookie **names** present (not values)
- whether warmup completed

### D. Tests

- unit tests with fake context/page
- no live network required for CI

## Risks

- Page-based fetch slower; keep serialized worker lock.
- CloakBrowser API differences vs Playwright pure.
