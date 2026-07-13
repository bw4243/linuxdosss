# Design

## Backend `/session/verify`

Flow:

1. Load API cookies; optional CDP sync if auth missing.
2. If still no `_t`+`_forum_session` → `无有效 cookie`.
3. Online probe: `GET /notifications.json?limit=1`
   - **200** → `valid=true` (session accepted). Optionally best-effort fetch username via `session/current.json` if that returns 200+user fields; ignore 404.
   - **401/403** + body/error_type `not_logged_in` or equivalent → `cookie 已过期，请重新登录`
   - **challenge HTML** → Cloudflare message
   - other HTTP → include status in message, not blanket expired unless clearly auth
4. Network errors → `验证请求失败: ...`

## Frontend

- After verify result with `valid=false`, always show recovery card:
  - operator+: 刷新 Cookie
  - everyone: re-login command hint (`bootstrap_login_profile.py` / 刷新指引)
- Keep existing not-logged-in card for local missing cookies.
- Optionally show small note under local badge: local presence ≠ online validity (one line under verify).

## Tests

- Backend: notifications not_logged_in; notifications 200; current.json no longer sole call
- Frontend: verify fail while local logged_in shows recovery text/button
