# Design: etfResearch swing optional YesCaptcha

## Architecture

```
warmup-swing-profile [--yescaptcha]
        │
        ├─ (default) warm_up_nodriver_profile(...)  # unchanged
        │
        └─ --yescaptcha
              ├─ load credentials (config.yaml / env fallback)
              ├─ open headed nodriver profile (same as warmup)
              ├─ detect challenge
              ├─ extract websiteKey (network URL / DOM)
              ├─ YesCaptchaClient.solve_turnstile(url, sitekey)
              ├─ inject token best-effort into page
              ├─ wait + re-detect challenge
              └─ exit 0 only if not challenged
```

Modules (all under etfResearch):

| Module | Responsibility |
|---|---|
| `etf_research/yescaptcha.py` (new) | HTTP client: createTask, getTaskResult, solve_turnstile; no secrets in logs |
| `etf_research/config_credentials.py` or helpers in existing load path | load `yesCaptcha_key` / api base (prefer reuse `_load_config` pattern without circular imports) |
| `etf_research/swing/runtime_probe.py` | extend warmup path or add `warm_up_nodriver_profile_with_yescaptcha(...)` |
| `etf_research/radar/cli.py` | `--yescaptcha` flag + wire credentials base-dir |
| `etf_research/cloudflare.py` | optional: shared `extract_turnstile_sitekey(urls|html)` if pure helper fits; else keep in swing/yescaptcha helpers |

## Contracts

### YesCaptchaClient

```python
@dataclass
class TurnstileSolveResult:
    ok: bool
    status: str  # ready | timeout | error | ...
    error_code: str | None
    token_len: int | None
    user_agent: str | None
    # token held in memory only; not __repr__'d

class YesCaptchaClient:
    def __init__(self, client_key: str, api_base: str = "https://api.yescaptcha.com", ...): ...
    def solve_turnstile(self, website_url: str, website_key: str, *, task_type="TurnstileTaskProxyless", ...) -> TurnstileSolveResult: ...
```

- Default poll: ~3s interval, max ~120s (align docs 10–80s + margin)
- Never include token/client_key in `str`/`repr` of public results used by CLI prints

### Config resolution order

1. `client_key`: `credentials.yesCaptcha_key` from `{base_dir}/config.yaml`; fallback `YESCAPTCHA_CLIENT_KEY` env
2. `api_base`: `YESCAPTCHA_API_BASE` env → `credentials.yesCaptcha_api_base` → `https://api.yescaptcha.com`

### Sitekey extraction

Priority:

1. Resource/request URLs matching `challenges.cloudflare.com/.../0x4.../`
2. HTML/DOM `data-sitekey`
3. Explicit `--sitekey` CLI override (optional, useful when discovery fails)

### Token injection (best-effort)

1. Set `input[name=cf-turnstile-response]` value if present
2. If `window.turnstile` callbacks exist, attempt documented callback patterns carefully
3. Short wait; re-check challenge
4. No claim of universal Managed Challenge bypass

### Success / exit codes

| Situation | Exit |
|---|---|
| no `--yescaptcha`, warmup completes | 0 (existing) |
| `--yescaptcha`, missing key | 1 |
| `--yescaptcha`, solve/API error or still challenged | 1 |
| `--yescaptcha`, page no longer challenged | 0 |

CLI stdout may print: `yescaptcha_status=...`, `sitekey_found=true/false`, `challenge_cleared=true/false` — never token.

## Compatibility

- Default CLI path: zero behavior change
- Document boundary change: “default no solve; opt-in third-party solver allowed”
- No change to parquet schemas / probe collection_status unless warmup writes none today (warmup currently no probe row — keep it that way)

## Security

- Do not commit `config.yaml` secrets into tests
- Tests use env monkeypatch / temp config files with fake keys
- Avoid writing token to disk reports

## Rollback

- Remove flag wiring; delete `yescaptcha.py`; docs revert sentence — no data migration
