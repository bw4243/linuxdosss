# CDKey Auto-Claim Evidence Gate

Date: 2026-06-09

Decision: **NO-GO**

Auto-claim must remain disabled by default. The current repository has a fixture-driven claim contract, but it does not have a live browser-exported HAR capture or real successful receive sample from Linux.do. Without that evidence, the project should keep CDKey monitoring in `push_only` operation and use notifications/telemetry for manual operator decisions.

## Evidence Inventory

- Existing protocol fixture: `content_watch/tests/fixtures/cdkey_claim_receive_get.har.json`
- Existing protocol note: `docs/cdkey_claim_protocol.md`
- Current fixture baseline: `GET https://cdk.linux.do/receive/<uuid>` with response text containing `领取成功`
- Missing release evidence: live browser-exported HAR capture
- Missing release evidence: real receive/claim result sample approved by the user for use as protocol evidence

The committed fixture is an implementation contract for tests. It is not live-site proof.

## Current Safety State

- Default CDKey mode: `push_only`
- Default `risk_acknowledged`: `false`
- Auto-claim default: disabled
- Any switch to `auto_claim` must explicitly submit `risk_acknowledged=true`
- Claim ticks require `enabled=true`, `mode=auto_claim`, and `risk_acknowledged=true`

## Future HAR Capture Instructions

Use the operator-assisted workflow in `docs/cdkey_live_har_capture.md` for capture, sanitation, and validation. The workflow opens a blank browser context with HAR recording; the operator manually visits the receive URL.

Only perform these steps after explicit user approval for browser capture. Do not perform a live claim automatically.

1. Start from a fresh browser session authenticated to Linux.do.
2. Open developer tools network capture before visiting a CDKey receive URL.
3. Visit the receive URL manually.
4. Export the browser network capture as HAR.
5. Sanitize cookies, tokens, IPs, session headers, and unrelated requests.
6. Keep only the receive exchange needed to prove method, URL, request headers that matter, response status, redirect behavior, and stable response markers.
7. Save the sanitized fixture under `content_watch/tests/fixtures/` with a name that includes `live`.
8. Mark the fixture with `"linuxdosss_live_browser_exported_har": true`.
9. Update `docs/cdkey_claim_protocol.md` before changing transport or classifier code.
10. Write the failing classifier or transport test from the updated fixture first.

## Manual Claim Safety Boundary

- Manual claim is a deliberate operator action, not a background default.
- Manual claim must not bypass mode, risk acknowledgement, daily limit, final-status checks, invalid URL checks, or failure cooldown.
- If a manual claim hits login, captcha, Cloudflare, 401, 403, or 429 behavior, treat it as risk-control stop evidence.
- Do not retry failed claims inside `claim_failure_cooldown_minutes`.
- Do not enable auto-claim globally based on a single synthetic fixture.

## Push-Only Observation Guidance

Operators should use the CDKey page and status script to observe:

- latest CDKey scan runs;
- detected receive URLs;
- push status;
- manual queue count;
- recent claim events;
- risk-control stop events;
- latest scan or claim errors.

The expected operating mode remains `push_only` until a later go decision is documented.

## Re-Evaluation Checklist

Change the decision from **NO-GO** to **GO** only when all items are true:

- A real `https://cdk.linux.do/receive/<uuid>` sample or live browser-exported HAR exists.
- The fixture is sanitized and committed.
- `docs/cdkey_claim_protocol.md` is updated from that fixture.
- A failing classifier or transport test is written before implementation changes.
- Risk-control states are covered by tests.
- Duplicate/already-claimed, expired/unavailable, blocked, failed, and success statuses are covered by tests.
- Auto-claim remains disabled by default.
- The user explicitly approves the go decision.

## Local Gate Command

Run:

```bash
python3 scripts/check_cdkey_auto_claim_gate.py
```

Current expected result:

```json
{
  "decision": "no_go",
  "has_fixture": true,
  "has_live_har": false,
  "default_mode": "push_only",
  "risk_acknowledged_default": false,
  "auto_claim_default_enabled": false
}
```
