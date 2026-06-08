# CDKey Claim Protocol

The CDKey receive flow is represented by `content_watch/tests/fixtures/cdkey_claim_receive_get.har.json`.

Current fixture baseline:

- Method: `GET`
- URL shape: `https://cdk.linux.do/receive/<uuid>`
- Successful response text contains `领取成功`

This repository does not yet include a live browser-exported HAR capture. Treat the committed fixture as the current implementation contract until a real capture is available.

The claim transport must remain fixture-driven. If a future live capture shows a different method, CSRF requirement, redirect behavior, or response marker, update the HAR fixture first and let classifier/transport tests drive the implementation change.
