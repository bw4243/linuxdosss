# Web Admin Watchdog Runbook

This runbook describes how to run the conservative Web Admin watchdog for
keyword and CDKey monitoring.

The watchdog does not change keyword rules, CDKey detection, push strategy, or
CDKey claim behavior. It only checks runtime health and takes bounded recovery
actions.

## Dry Run

Run this first:

```bash
python3 scripts/watchdog_web_admin.py --dry-run --db user_data/web_admin.db
```

The command prints JSON:

```json
{
  "action": "none",
  "executed": false,
  "exit_code": 0,
  "http_ok": true,
  "operator_required": false,
  "reason": "healthy"
}
```

## Exit Codes

- `0`: healthy, or a recovery action was selected/executed.
- `1`: watchdog itself could not inspect or recover the runtime.
- `3`: operator action is required.

Exit code `3` is expected for login/cookie/Cloudflare problems. Restarting the
process is not enough for those cases; refresh cookies first.

## Live Commands

Process-only recovery does not require Web Admin credentials:

```bash
python3 scripts/watchdog_web_admin.py \
  --db user_data/web_admin.db \
  --base-url http://127.0.0.1:7396 \
  --start-command "./start_web_admin.sh 7396"
```

Restarting the watch loop requires either a bearer token:

```bash
python3 scripts/watchdog_web_admin.py \
  --token "$WEB_ADMIN_TOKEN"
```

or protected environment variables for login:

```bash
python3 scripts/watchdog_web_admin.py \
  --username "$WEB_ADMIN_USER" \
  --password "$WEB_ADMIN_PASSWORD"
```

Do not put passwords directly in crontab. Use a restricted environment file
with permissions such as `chmod 600`.

## Cron Example

Run every five minutes:

```cron
*/5 * * * * cd /home/oa/Develop/linuxdosss && /usr/bin/python3 scripts/watchdog_web_admin.py --db user_data/web_admin.db --base-url http://127.0.0.1:7396 --start-command "./start_web_admin.sh 7396" >> /tmp/linuxdosss_watchdog.log 2>&1
```

If watch-loop restart should be automatic, load credentials from a protected
shell wrapper instead of writing them into crontab.

## systemd User Timer

Example service:

```ini
[Unit]
Description=LinuxDo Web Admin watchdog

[Service]
Type=oneshot
WorkingDirectory=/home/oa/Develop/linuxdosss
ExecStart=/usr/bin/python3 scripts/watchdog_web_admin.py --db user_data/web_admin.db --base-url http://127.0.0.1:7396 --start-command "./start_web_admin.sh 7396"
```

Example timer:

```ini
[Unit]
Description=Run LinuxDo Web Admin watchdog every five minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
Unit=linuxdosss-watchdog.service

[Install]
WantedBy=timers.target
```

Enable:

```bash
systemctl --user daemon-reload
systemctl --user enable --now linuxdosss-watchdog.timer
```

## Cloudflare And Cookie Failures

When the latest keyword or CDKey run reports `cloudflare_challenge` or
`auth_expired`, the watchdog returns `operator_required` and exit code `3`.

Recovery path:

1. Run the cookie refresh helper. It first tries the open Chrome DevTools
   endpoint, then the browser profile. If a Cloudflare challenge requires a
   visible browser, it opens Chrome and waits for the operator to finish login
   and verification:

   ```bash
   python3 refresh_api_cookies.py --once --open-browser-on-failure --manual-timeout 600
   ```

2. Confirm the API cookie file is complete without printing cookie values:

   ```bash
   python3 - <<'PY'
   import json
   from pathlib import Path
   p = Path("dev_data/user_data/cookies.json")
   data = json.loads(p.read_text())
   print("has _t:", bool(data.get("_t")))
   print("has _forum_session:", bool(data.get("_forum_session")))
   print("has cf_clearance:", bool(data.get("cf_clearance")))
   PY
   ```

3. In Web Admin, run Login Status -> Online Verify, or call
   `GET /session/verify`. It must return `valid=true` before watch recovery.
4. Run:

   ```bash
   python3 scripts/watchdog_web_admin.py --dry-run --db user_data/web_admin.db
   ```

5. If status is healthy, leave the service running.

This is intentional. Blind restarts do not solve expired login cookies and can
hide the real cause.

## CDKey Safety

The watchdog does not enable auto-claim and does not claim CDKeys. It only
starts/restarts the monitoring runtime when configured to do so. Existing
`push_only` CDKey behavior remains unchanged.
