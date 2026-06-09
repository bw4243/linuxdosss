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
