# CDKey Live HAR Capture Runbook

This workflow captures live browser evidence for a single CDKey receive URL. It is evidence collection only. It must not be used to automate claiming, retrying, batching, or bypassing risk controls.

## Safety Boundary

- The browser helper opens a blank browser context with HAR recording.
- The operator manually visits one receive URL.
- Raw HAR files may contain secrets and must not be committed.
- Sanitized HAR files must pass validation before they are considered evidence.
- A passing validator does not approve automatic claiming.
- Default CDKey settings must remain `mode=push_only` and `risk_acknowledged=false`.

## Capture

Run:

```bash
python3 scripts/capture_cdkey_live_har.py --url https://cdk.linux.do/receive/<uuid>
```

The raw HAR is written under:

```text
.evidence/cdkey/raw/
```

The `.evidence/` directory is ignored by git. Do not move raw HAR files into tracked paths.

To inspect the command without launching a browser:

```bash
python3 scripts/capture_cdkey_live_har.py --url https://cdk.linux.do/receive/<uuid> --dry-run
```

## Sanitize

Run:

```bash
python3 scripts/sanitize_cdkey_live_har.py \
  --input .evidence/cdkey/raw/<file>.har.json \
  --output content_watch/tests/fixtures/cdkey_live_receive_get.har.json \
  --url https://cdk.linux.do/receive/<uuid>
```

The sanitizer keeps exactly one target receive exchange and removes unrelated requests, cookies, authorization headers, set-cookie headers, CSRF headers, and token-like headers.

## Validate

Run:

```bash
python3 scripts/check_cdkey_live_har.py content_watch/tests/fixtures/cdkey_live_receive_get.har.json
```

The validator requires:

- `linuxdosss_live_browser_exported_har=true`;
- `linuxdosss_sanitized=true`;
- canonical `linuxdosss_target_receive_url`;
- exactly one retained receive exchange;
- no retained cookie arrays;
- no sensitive headers;
- a parseable CDKey receive exchange.

## Re-Evaluate The Gate

After validation passes, run:

```bash
python3 scripts/check_cdkey_auto_claim_gate.py
```

The auto-claim decision still requires explicit user approval. Live HAR evidence alone does not change operational defaults and does not enable `auto_claim`.

## Related Documents

- `docs/cdkey_auto_claim_evidence_gate.md`
- `docs/cdkey_claim_protocol.md`
