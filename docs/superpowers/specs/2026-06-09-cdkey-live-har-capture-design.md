# CDKey Live HAR Capture Design

Date: 2026-06-09

## Purpose

Build a semi-automated CDKey live HAR capture workflow for Linux.do receive links. The workflow helps an operator collect, sanitize, and validate browser-exported evidence for `https://cdk.linux.do/receive/<uuid>` without enabling automatic claiming.

This design covers evidence capture only. It does not change the default CDKey mode, does not perform background claiming, and does not change the auto-claim decision to GO by itself.

## Current State

The project already has:

- CDKey detection and push-only monitoring.
- CDKey settings with default `mode=push_only`.
- `risk_acknowledged=false` by default.
- A synthetic HAR fixture at `content_watch/tests/fixtures/cdkey_claim_receive_get.har.json`.
- Protocol extraction in `content_watch/cdkey_protocol.py`.
- A release gate in `scripts/check_cdkey_auto_claim_gate.py`.
- A documented NO-GO decision in `docs/cdkey_auto_claim_evidence_gate.md`.

The remaining blocker is a live browser-exported receive exchange. The existing synthetic fixture is a test contract, not production evidence.

## Goals

1. Provide a browser-assisted capture command that records HAR while the operator manually visits a receive URL.
2. Provide a sanitizer that removes sensitive data and unrelated requests from the captured HAR.
3. Provide a validator that checks whether a sanitized HAR is acceptable release evidence.
4. Extend protocol parsing so the project can classify live receive exchanges without performing claims.
5. Document the exact operator workflow and safety boundary.

## Non-Goals

- No automatic receive URL discovery.
- No automatic clicking, retrying, batching, or claiming.
- No automatic switch from `push_only` to `auto_claim`.
- No storage or commit of raw browser HAR files.
- No attempt to bypass login, captcha, Cloudflare, 401, 403, or 429 behavior.

## User Workflow

1. The operator runs the capture helper with a single receive URL.
2. The helper launches a browser context with HAR recording enabled.
3. The operator manually completes any login or navigation steps and manually opens the receive URL.
4. The helper writes a raw HAR to an ignored evidence directory.
5. The operator runs the sanitizer against the raw HAR.
6. The sanitizer writes a sanitized HAR under `content_watch/tests/fixtures/`.
7. The operator runs the validator.
8. The auto-claim gate may be re-evaluated only after the sanitized HAR passes validation and the user explicitly approves the GO decision.

## Components

### Capture Helper

File: `scripts/capture_cdkey_live_har.py`

Responsibilities:

- Accept exactly one canonical receive URL.
- Start a browser context with HAR recording.
- Keep the browser open until the operator confirms capture is complete.
- Save the raw HAR outside tracked fixture paths, under `.evidence/cdkey/raw/` by default.
- Refuse non-CDKey receive URLs.

The helper is allowed to automate browser setup and HAR recording only. It must not click the page, retry the receive URL, or infer success.

### Sanitizer

File: `scripts/sanitize_cdkey_live_har.py`

Responsibilities:

- Read a raw HAR file.
- Keep only requests whose normalized URL is the target CDKey receive URL.
- Remove sensitive request and response headers, including cookies, authorization, proxy authorization, set-cookie, CSRF tokens, and custom token-like headers.
- Remove unrelated domains and unrelated requests.
- Preserve enough fields to prove method, canonical URL, status code, redirect behavior, and stable response markers.
- Add top-level metadata:

```json
{
  "linuxdosss_live_browser_exported_har": true,
  "linuxdosss_sanitized": true,
  "linuxdosss_target_receive_url": "https://cdk.linux.do/receive/<uuid>"
}
```

The sanitizer must fail closed. If it cannot find exactly one receive exchange for the target URL, it should exit non-zero and produce no sanitized fixture.

### Validator

File: `scripts/check_cdkey_live_har.py`

Responsibilities:

- Confirm the sanitized HAR has `linuxdosss_live_browser_exported_har=true`.
- Confirm `linuxdosss_sanitized=true`.
- Confirm the target URL is canonical.
- Confirm every retained request belongs to `https://cdk.linux.do/receive/<uuid>`.
- Confirm sensitive headers are absent.
- Confirm the protocol parser can extract a receive exchange.
- Report a JSON summary suitable for CI and manual review.

The validator is evidence validation, not a GO decision. It should not enable auto-claim or mutate settings.

### Protocol Parser

File: `content_watch/cdkey_protocol.py`

Responsibilities:

- Continue extracting the receive exchange from HAR text.
- Preserve current fields: method, URL, status code, response text.
- Add optional classification of response state:
  - `success`
  - `already_claimed`
  - `expired_or_unavailable`
  - `login_required`
  - `risk_blocked`
  - `rate_limited`
  - `unknown`

Classification must be conservative. Unknown or risk-control responses must not be treated as success.

### Documentation

File: `docs/cdkey_live_har_capture.md`

Responsibilities:

- Explain when this workflow should be used.
- Explain how to run capture, sanitize, and validate commands.
- Explain that raw HAR files may contain secrets and must not be committed.
- Explain that a passing live HAR validator does not automatically approve auto-claim.
- Link back to `docs/cdkey_auto_claim_evidence_gate.md` and `docs/cdkey_claim_protocol.md`.

## Data and File Handling

Raw HAR files should be written under `.evidence/cdkey/raw/`. This path must be ignored by git.

Sanitized HAR fixtures may be committed only after validation passes. Their names must include both `cdkey` and `live`, for example:

```text
content_watch/tests/fixtures/cdkey_live_receive_get.har.json
```

The existing gate discovers live evidence by looking for `*cdkey*live*.har.json` with `linuxdosss_live_browser_exported_har=true`, so the naming and metadata must remain compatible with that gate.

## Safety Rules

- Default CDKey settings remain `mode=push_only` and `risk_acknowledged=false`.
- Raw HAR files are never committed.
- Sanitized HAR files must not contain cookie, authorization, set-cookie, CSRF, or token-like headers.
- Login, captcha, Cloudflare, 401, 403, and 429 responses are risk-control evidence, not errors to bypass.
- A single validated live HAR is evidence for protocol review, not permission to enable auto-claim.

## Testing Strategy

Use TDD for implementation.

Required tests:

- Sanitizer rejects HAR files with zero receive exchanges.
- Sanitizer rejects HAR files with multiple target receive exchanges.
- Sanitizer removes sensitive headers.
- Sanitizer removes unrelated requests.
- Sanitizer writes required live/sanitized metadata.
- Validator rejects missing live metadata.
- Validator rejects unsanitized HAR.
- Validator rejects retained non-CDKey requests.
- Validator accepts a sanitized live HAR fixture.
- Protocol parser classifies success, login-required, rate-limited, risk-blocked, expired/unavailable, already-claimed, and unknown states conservatively.
- Auto-claim gate remains safe when no validated live fixture exists.

## Acceptance Criteria

- Operators can run a documented browser-assisted capture workflow without automating a claim.
- A raw HAR can be sanitized into a minimal, commit-safe fixture.
- A sanitized live HAR can be validated by a local script.
- The existing auto-claim gate remains NO-GO unless live evidence is explicitly present.
- No default settings enable auto-claim.
- Tests cover sanitizer, validator, parser classification, and gate safety.

## Implementation Choices

The capture helper should use the existing Playwright dependency from `web_admin/frontend/package.json`. The Python entrypoint may shell out to a small Playwright script or document the exact `npx playwright` command, but the implementation should not add a second browser automation stack.

The first implementation should support one receive URL per capture. Batch capture should stay out of scope because it increases automation and rate-control risk.
