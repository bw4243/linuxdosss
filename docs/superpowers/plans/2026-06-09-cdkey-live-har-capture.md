# CDKey Live HAR Capture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a semi-automated CDKey live HAR capture, sanitize, and validation workflow without enabling automatic claiming.

**Architecture:** Keep the feature as offline tooling around the existing CDKey protocol parser. Python owns URL validation, HAR sanitization, evidence validation, protocol classification, and documentation; the browser capture helper uses the existing Playwright dependency only to record a HAR while the operator acts manually.

**Tech Stack:** Python 3, pytest, existing `content_watch` parsing helpers, existing frontend Playwright dependency under `web_admin/frontend`.

---

## File Structure

- Modify `content_watch/cdkey_protocol.py`: add conservative response-state classification and HAR metadata/header helpers.
- Modify `content_watch/tests/test_cdkey_protocol.py`: add parser classification tests.
- Create `content_watch/cdkey_live_har.py`: sanitize and validate live HAR evidence.
- Create `content_watch/tests/test_cdkey_live_har.py`: sanitizer and validator tests.
- Create `scripts/sanitize_cdkey_live_har.py`: CLI wrapper around sanitizer.
- Create `scripts/check_cdkey_live_har.py`: CLI wrapper around validator.
- Create `scripts/capture_cdkey_live_har.py`: documented Playwright-assisted capture entrypoint that records a HAR while the operator manually visits a URL.
- Create `web_admin/frontend/scripts/capture-cdkey-live-har.mjs`: Playwright browser/HAR implementation used by the Python capture entrypoint.
- Modify `.gitignore`: ignore `.evidence/`.
- Create `docs/cdkey_live_har_capture.md`: operator runbook.
- Modify `docs/cdkey_claim_protocol.md`: document live-HAR evidence workflow and conservative states.
- Modify `scripts/check_web_monitor.py`: include focused live-HAR tests in the Web Monitor regression suite.

## Task 1: Protocol Classification

**Files:**
- Modify: `content_watch/cdkey_protocol.py`
- Modify: `content_watch/tests/test_cdkey_protocol.py`

- [ ] **Step 1: Write failing parser classification tests**

Append these tests to `content_watch/tests/test_cdkey_protocol.py`:

```python
import json


def _har_with_response(text: str, *, status: int = 200) -> str:
    return json.dumps(
        {
            "log": {
                "entries": [
                    {
                        "request": {
                            "method": "GET",
                            "url": "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
                        },
                        "response": {"status": status, "content": {"text": text}},
                    }
                ]
            }
        }
    )


def test_extract_cdkey_receive_exchange_classifies_success() -> None:
    exchange = extract_cdkey_receive_exchange(_har_with_response("领取成功，奖励已发放"))
    assert exchange.state == "success"


def test_extract_cdkey_receive_exchange_classifies_risk_states() -> None:
    cases = [
        ("请先登录后再领取", 200, "login_required"),
        ("请求过于频繁，请稍后再试", 429, "rate_limited"),
        ("Cloudflare captcha challenge", 403, "risk_blocked"),
        ("已经领取过该兑换码", 200, "already_claimed"),
        ("兑换码已过期或不可用", 200, "expired_or_unavailable"),
        ("无法识别的响应", 200, "unknown"),
    ]
    for text, status, expected in cases:
        exchange = extract_cdkey_receive_exchange(_har_with_response(text, status=status))
        assert exchange.state == expected
```

- [ ] **Step 2: Run RED**

Run:

```bash
pytest content_watch/tests/test_cdkey_protocol.py -q
```

Expected: fails because `CDKeyReceiveExchange` has no `state` field.

- [ ] **Step 3: Implement minimal classification**

Update `content_watch/cdkey_protocol.py` so `CDKeyReceiveExchange` includes `state: CDKeyReceiveState`, where:

```python
CDKeyReceiveState = Literal[
    "success",
    "already_claimed",
    "expired_or_unavailable",
    "login_required",
    "risk_blocked",
    "rate_limited",
    "unknown",
]
```

Add a pure helper `classify_cdkey_receive_response(status_code: int, response_text: str) -> CDKeyReceiveState` with conservative string/status matching. `extract_cdkey_receive_exchange()` should set `state=classify_cdkey_receive_response(...)`.

- [ ] **Step 4: Run GREEN**

Run:

```bash
pytest content_watch/tests/test_cdkey_protocol.py -q
```

Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add content_watch/cdkey_protocol.py content_watch/tests/test_cdkey_protocol.py
git commit -m "feat(cdkey): classify receive har responses"
```

## Task 2: Live HAR Sanitizer and Validator

**Files:**
- Create: `content_watch/cdkey_live_har.py`
- Create: `content_watch/tests/test_cdkey_live_har.py`
- Create: `scripts/sanitize_cdkey_live_har.py`
- Create: `scripts/check_cdkey_live_har.py`

- [ ] **Step 1: Write failing sanitizer and validator tests**

Create `content_watch/tests/test_cdkey_live_har.py` with tests for:

```python
def test_sanitize_live_har_removes_sensitive_headers_and_unrelated_requests(tmp_path):
    raw = {
        "log": {
            "entries": [
                {
                    "request": {
                        "method": "GET",
                        "url": "https://example.com/other",
                        "headers": [{"name": "Cookie", "value": "secret"}],
                    },
                    "response": {"status": 200, "headers": [], "content": {"text": "other"}},
                },
                {
                    "request": {
                        "method": "GET",
                        "url": "https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e",
                        "headers": [
                            {"name": "Cookie", "value": "secret"},
                            {"name": "Authorization", "value": "Bearer secret"},
                            {"name": "User-Agent", "value": "browser"},
                        ],
                    },
                    "response": {
                        "status": 200,
                        "headers": [{"name": "Set-Cookie", "value": "secret"}],
                        "content": {"text": "领取成功"},
                    },
                },
            ]
        }
    }
    sanitized = sanitize_cdkey_live_har(raw, TARGET_URL)
    assert sanitized["linuxdosss_live_browser_exported_har"] is True
    assert sanitized["linuxdosss_sanitized"] is True
    assert len(sanitized["log"]["entries"]) == 1
    assert validate_cdkey_live_har(sanitized).valid is True
```

Also test zero receive exchanges, duplicate target exchanges, missing live metadata, unsanitized HAR, retained non-CDKey requests, and token-like headers.

- [ ] **Step 2: Run RED**

Run:

```bash
pytest content_watch/tests/test_cdkey_live_har.py -q
```

Expected: fails because `content_watch.cdkey_live_har` does not exist.

- [ ] **Step 3: Implement sanitizer and validator**

Create `content_watch/cdkey_live_har.py` with:

- `SENSITIVE_HEADER_NAMES`
- `sanitize_cdkey_live_har(payload: dict, target_receive_url: str) -> dict`
- `validate_cdkey_live_har(payload: dict) -> CDKeyLiveHarValidation`
- `load_har(path: Path) -> dict`
- `write_har(path: Path, payload: dict) -> None`

Validation should return a dataclass with `valid: bool`, `errors: tuple[str, ...]`, `receive_url: str | None`, `method: str | None`, `status_code: int | None`, and `state: str | None`.

- [ ] **Step 4: Add CLI wrappers**

Create `scripts/sanitize_cdkey_live_har.py`:

```bash
python3 scripts/sanitize_cdkey_live_har.py --input .evidence/cdkey/raw/sample.har.json --output content_watch/tests/fixtures/cdkey_live_receive_get.har.json --url https://cdk.linux.do/receive/<uuid>
```

Create `scripts/check_cdkey_live_har.py`:

```bash
python3 scripts/check_cdkey_live_har.py content_watch/tests/fixtures/cdkey_live_receive_get.har.json
```

Both CLIs should print JSON summaries and return non-zero on invalid input.

- [ ] **Step 5: Run GREEN**

Run:

```bash
pytest content_watch/tests/test_cdkey_live_har.py -q
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```bash
git add content_watch/cdkey_live_har.py content_watch/tests/test_cdkey_live_har.py scripts/sanitize_cdkey_live_har.py scripts/check_cdkey_live_har.py
git commit -m "feat(cdkey): add live har sanitizer and validator"
```

## Task 3: Capture Helper and Runbook

**Files:**
- Create: `scripts/capture_cdkey_live_har.py`
- Create: `web_admin/frontend/scripts/capture-cdkey-live-har.mjs`
- Modify: `.gitignore`
- Create: `docs/cdkey_live_har_capture.md`
- Modify: `docs/cdkey_claim_protocol.md`

- [ ] **Step 1: Write failing capture helper tests**

Create `tests/test_cdkey_live_har_capture_cli.py` to verify:

- invalid receive URLs are rejected;
- `build_capture_command()` points at `web_admin/frontend/scripts/capture-cdkey-live-har.mjs`;
- default raw output path is under `.evidence/cdkey/raw/`;
- the helper exposes a dry-run mode that prints the command without launching a browser.

- [ ] **Step 2: Run RED**

Run:

```bash
pytest tests/test_cdkey_live_har_capture_cli.py -q
```

Expected: fails because `scripts.capture_cdkey_live_har` does not exist.

- [ ] **Step 3: Implement capture helper**

Create a Python entrypoint that validates the URL, builds the Playwright command, creates `.evidence/cdkey/raw/`, supports `--dry-run`, and otherwise runs the Node script from `web_admin/frontend`.

Create the Node script so it starts Chromium, records HAR to the requested path, opens the receive URL, waits for operator input in the terminal, then closes the context. It must not click or retry.

- [ ] **Step 4: Update gitignore and docs**

Add `.evidence/` to `.gitignore`.

Create `docs/cdkey_live_har_capture.md` with exact commands:

```bash
python3 scripts/capture_cdkey_live_har.py --url https://cdk.linux.do/receive/<uuid>
python3 scripts/sanitize_cdkey_live_har.py --input .evidence/cdkey/raw/<file>.har.json --output content_watch/tests/fixtures/cdkey_live_receive_get.har.json --url https://cdk.linux.do/receive/<uuid>
python3 scripts/check_cdkey_live_har.py content_watch/tests/fixtures/cdkey_live_receive_get.har.json
python3 scripts/check_cdkey_auto_claim_gate.py
```

Update `docs/cdkey_claim_protocol.md` to mention live evidence, sanitized metadata, and conservative states.

- [ ] **Step 5: Run GREEN**

Run:

```bash
pytest tests/test_cdkey_live_har_capture_cli.py -q
python3 scripts/capture_cdkey_live_har.py --url https://cdk.linux.do/receive/5efbf0cf-8db9-4e1a-9a93-454d05c33a0e --dry-run
```

Expected: tests pass and dry-run prints the Playwright command without launching a browser.

- [ ] **Step 6: Commit**

```bash
git add scripts/capture_cdkey_live_har.py web_admin/frontend/scripts/capture-cdkey-live-har.mjs tests/test_cdkey_live_har_capture_cli.py .gitignore docs/cdkey_live_har_capture.md docs/cdkey_claim_protocol.md
git commit -m "feat(cdkey): add live har capture helper"
```

## Task 4: Regression Gate Integration

**Files:**
- Modify: `scripts/check_web_monitor.py`
- Modify: `tests/test_check_web_monitor.py`
- Modify: `docs/cdkey_auto_claim_evidence_gate.md`

- [ ] **Step 1: Write failing regression-suite test**

Update `tests/test_check_web_monitor.py` to assert `build_commands()` includes:

```python
[python_executable, "-m", "pytest", "content_watch/tests/test_cdkey_live_har.py", "-q"]
[python_executable, "-m", "pytest", "tests/test_cdkey_live_har_capture_cli.py", "-q"]
```

- [ ] **Step 2: Run RED**

Run:

```bash
pytest tests/test_check_web_monitor.py -q
```

Expected: fails because the new test groups are not included.

- [ ] **Step 3: Implement regression integration**

Update `scripts/check_web_monitor.py` so focused live-HAR tests run near the existing auto-claim gate tests.

Update `docs/cdkey_auto_claim_evidence_gate.md` to point operators at `docs/cdkey_live_har_capture.md`.

- [ ] **Step 4: Run focused GREEN**

Run:

```bash
pytest tests/test_check_web_monitor.py tests/test_cdkey_auto_claim_gate.py content_watch/tests/test_cdkey_protocol.py content_watch/tests/test_cdkey_live_har.py tests/test_cdkey_live_har_capture_cli.py -q
python3 scripts/check_cdkey_auto_claim_gate.py
```

Expected: tests pass; auto-claim gate remains safe unless a live fixture is intentionally present.

- [ ] **Step 5: Run full Web Monitor verification**

Run:

```bash
python3 scripts/check_web_monitor.py
git diff --check
git status --short
```

Expected: Web Monitor regression suite passes; diff check passes; status shows only intended tracked changes before commit.

- [ ] **Step 6: Commit**

```bash
git add scripts/check_web_monitor.py tests/test_check_web_monitor.py docs/cdkey_auto_claim_evidence_gate.md
git commit -m "test(cdkey): include live har workflow checks"
```

## Review and Completion

- [ ] **Step 1: Request subagent code review**

Request a reviewer over the full task range from commit `ba27713` to HEAD, with the spec and this plan as requirements.

- [ ] **Step 2: Fix Critical and Important findings**

Use TDD for any behavioral fixes. Commit each fix.

- [ ] **Step 3: Final audit**

Run:

```bash
python3 scripts/check_cdkey_auto_claim_gate.py
python3 scripts/check_web_monitor.py
git diff --check
git status --short
rg -n "T[O]DO|T[B]D|implement[ ]later|fill[ ]in" docs/cdkey_live_har_capture.md docs/superpowers/plans/2026-06-09-cdkey-live-har-capture.md docs/superpowers/specs/2026-06-09-cdkey-live-har-capture-design.md content_watch scripts tests
```

Expected: gates pass, no unsafe defaults, no relevant placeholders, and worktree is clean after final commit.
