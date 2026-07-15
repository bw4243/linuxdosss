# Implement checklist

Target tree: `/home/oa/Develop/etfResearch` (implementation happens there; Trellis task lives in linuxdosss).

## Order

1. **Client + pure helpers**
   - Add `src/etf_research/yescaptcha.py`
   - `extract_turnstile_sitekey_from_urls` / html helper
   - `YesCaptchaClient.solve_turnstile` with urllib or requests (match project deps; prefer stdlib urllib to avoid new hard dep)

2. **Tests (TDD-friendly)**
   - `tests/test_yescaptcha.py`: mock urlopen/create/poll ready/timeout/error; sitekey extract cases; no real network
   - CLI unit: `--yescaptcha` without key → non-zero (mock warmup if needed)

3. **Config load**
   - Reuse `_load_config` / credential helper from `radar/cli.py` or small shared function
   - Resolve key + api_base per design

4. **Warmup integration**
   - Extend `warm_up_nodriver_profile` with optional params **or** sibling function called only when flag set
   - Flow: open page → if challenge and yescaptcha enabled → extract → solve → inject → recheck
   - Keep manual wait path available (flag only adds solver attempt; may still allow remaining wait_seconds for human)

5. **CLI**
   - `warmup-swing-profile --yescaptcha`
   - optional `--sitekey`, optional `--base-dir` if needed for config.yaml location (default `.`)

6. **Docs**
   - README swing CF section: opt-in YesCaptcha, config keys, known Managed Challenge limits
   - Update “do not auto-solve” wording to “default no auto-solve; optional --yescaptcha”

## Validation

```bash
cd /home/oa/Develop/etfResearch
.venv/bin/python -m pytest tests/test_yescaptcha.py tests/test_cli.py -q
# optional manual (real key, may fail on Managed Challenge — not DoD):
# .venv/bin/python -m etf_research.radar.cli warmup-swing-profile --yescaptcha --base-dir .
```

## Risky points

- nodriver evaluate return shape is awkward — keep injection/detection defensive
- Real-site failure is expected; do not loosen exit criteria to greenwash
- Never log secrets

## Before `task.py start`

- [x] prd.md decisions complete
- [x] design.md written
- [x] implement.md written
- [x] user approval via goal: continue and implement

## Done (2026-07-14)

- Implemented in `/home/oa/Develop/etfResearch` (not a git repo):
  - `src/etf_research/yescaptcha.py`
  - `swing/runtime_probe.py` warmup opt-in
  - `radar/cli.py` `--yescaptcha`
  - `tests/test_yescaptcha.py`
  - README
- trellis-check: 55 passed; secret-leak on inject error fixed
- Real Managed Challenge still may fail (by design / spike)

## Post-merge traceability note (2026-07-15)

This Trellis entry is **documentation-only in linuxdosss**. The implementation
target is the separate, non-git tree `/home/oa/Develop/etfResearch`, so this
repository has no commit SHA to attach and did not re-review the external
implementation for correctness. The exact target paths and reproducible test
command above remain the evidence for the opt-in DoD; no credentials or solver
tokens are recorded here.
