# CDKey Claim Protocol

The CDKey receive flow is represented by `content_watch/tests/fixtures/cdkey_claim_receive_get.har.json`.

Current fixture baseline:

- Method: `GET`
- URL shape: `https://cdk.linux.do/receive/<uuid>`
- Successful response text contains `领取成功`

This repository does not yet include a live browser-exported HAR capture. Treat the committed fixture as the current implementation contract until a real capture is available.

The claim transport must remain fixture-driven. If a future live capture shows a different method, CSRF requirement, redirect behavior, or response marker, update the HAR fixture first and let classifier/transport tests drive the implementation change.

## Live HAR Evidence

Live browser evidence must be captured through the operator-assisted workflow in `docs/cdkey_live_har_capture.md`. Raw HAR files stay under `.evidence/` and must not be committed.

Only sanitized HAR files may be committed as fixtures. A sanitized live fixture must include:

```json
{
  "linuxdosss_live_browser_exported_har": true,
  "linuxdosss_sanitized": true,
  "linuxdosss_target_receive_url": "https://cdk.linux.do/receive/<uuid>"
}
```

The receive classifier is conservative. It may report:

- `success`
- `already_claimed`
- `expired_or_unavailable`
- `login_required`
- `risk_blocked`
- `rate_limited`
- `unknown`

Only explicit successful 2xx responses should classify as `success`. Login, captcha, Cloudflare, 401, 403, 429, and unknown responses are evidence for a stop or manual review, not permission to bypass risk controls.

## Auto-Claim Evidence Gate Blockers

`scripts/check_cdkey_auto_claim_gate.py` reports blocker codes so operators can
see why auto-claim is still `no_go`. The gate decision is `go` only when the
blocker list is empty.

- `validated_live_receive_har_required`: no sanitized live browser-exported HAR
  proves the current receive protocol.
- `protocol_doc_required`: this protocol document is missing.
- `default_mode_must_remain_push_only`: default CDKey settings are not
  `mode=push_only`.
- `risk_acknowledged_default_must_remain_false`: default CDKey settings do not
  keep `risk_acknowledged=false`.

The current release remains `no_go` until a validated live receive HAR exists.
Even then, default settings must remain safe unless a separate operator-approved
release decision explicitly changes them.
