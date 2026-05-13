# Auth & Token Storage

## Scenario: Web Admin SPA token handling

### 1. Scope / Trigger
- Trigger: Any change to `src/auth/AuthProvider.tsx`, `src/api/client.ts`, login/refresh/logout flows, or how tokens are persisted in the browser.
- Use code-spec depth for anything touching token storage, 401 handling, or session restoration.

### 2. Signatures

Client-side:
- `setAccessToken(token: string | null): void` — in-memory only
- `getAccessToken(): string | null`
- `api.{get,post,put,patch,delete}<T>(url, body?, options?) -> Promise<T>`
- `apiRequest<T>(url, options: RequestOptions) -> Promise<T>`
- `AuthProvider` context: `{ user, loading, error, login, logout, refreshUser }`
- `User = { username: string; role: 'viewer'|'operator'|'admin' }`

Backend endpoints the client expects (see `web_admin/README.md`):
- `POST /auth/login` — body `{username, password}`, returns `{access_token, token_type}` (+ sets `refresh_token` HttpOnly cookie when `WEB_ADMIN_REFRESH_ENABLED=true`)
- `POST /auth/refresh` — reads HttpOnly cookie, returns `{access_token}` on success
- `POST /auth/logout` — clears server session; client drops in-memory token
- `GET /auth/me` — returns `{username, role}`

### 3. Contracts

- **Access token lives only in a module-scope variable** (`client.ts::accessToken`). Never in `localStorage`, `sessionStorage`, `IndexedDB`, `document.cookie`, or DOM attributes.
- **Refresh token is never visible to JavaScript.** The server sets an HttpOnly cookie with `path=/auth`, `samesite=lax`, `secure=true` (except dev mode). The client only calls `POST /auth/refresh` with `credentials: 'include'`.
- **Every fetch goes through `apiRequest`**, which:
  - Adds `Authorization: Bearer <accessToken>` when a token is present and `skipAuth !== true`
  - Adds `X-Request-ID: <uuid>` for tracing
  - Sets `credentials: 'include'` so the refresh cookie is sent when needed
- **401 handling**: single retry after refresh succeeds. Concurrent 401s share one refresh promise (`refreshPromise` dedup). If refresh fails, clear the token and hard-redirect to `/login`.
- **On mount**, `AuthProvider` optimistically tries `POST /auth/refresh` once. A 401 response there is normal (feature flag off, or no cookie) and must not surface an error to the user.

### 4. Validation & Error Matrix

| Condition | Expected behavior |
|-----------|-------------------|
| `POST /auth/login` 200 | Store `access_token` in memory, call `/auth/me`, set user |
| `POST /auth/login` 401 | `ApiRequestError` surfaces error; `AuthProvider.error` is set |
| Any request 401 + token present | Attempt refresh → retry once → on failure clear token + redirect `/login` |
| Any request 401 + no token | Throw `ApiRequestError` without retry |
| Any request 403 | Throw `ApiRequestError` with "权限不足" message |
| Any request 5xx | Throw `ApiRequestError` with "服务器错误" message + parsed detail |
| `POST /auth/logout` fails | Still clear in-memory token + user (best-effort) |
| Refresh race (N concurrent 401s) | Exactly one `/auth/refresh` call; all requests retry with new token |

### 5. Good/Base/Bad Cases

- **Good**: User logs in → token in memory → SW registered → reload page → `AuthProvider` mounts → `/auth/refresh` returns new access token → `/auth/me` returns user → UI renders without a login prompt.
- **Base**: Refresh feature flag off. `POST /auth/refresh` returns 401. `AuthProvider` treats it as "no session" and lands on `/login`. Subsequent successful login still works.
- **Bad**: Persisting access/refresh tokens to `localStorage` to survive reloads. This violates the storage contract (XSS can read localStorage) and is explicitly forbidden.

### 6. Tests Required

- Unit: `hasMinRole('viewer', 'operator')` → false; `hasMinRole('admin', 'viewer')` → true.
- Unit: `apiRequest` retries exactly once after refresh succeeds; does not retry when refresh fails.
- Integration (manual for now): login → reload → `/auth/refresh` succeeds with feature flag on → UI stays logged in.
- Integration: login → `/auth/refresh` 401 with flag off → no error surfaced.

### 7. Wrong vs Correct

#### Wrong
```typescript
// Persists token across reloads but exposes it to any XSS.
localStorage.setItem('access_token', data.access_token);

// Or: reads refresh_token in JS to pass as a header.
const refresh = document.cookie.match(/refresh_token=([^;]+)/)?.[1];
await fetch('/auth/refresh', { headers: { 'X-Refresh': refresh! } });
```

#### Correct
```typescript
// Access token in memory only.
setAccessToken(data.access_token);

// Refresh via HttpOnly cookie — the browser attaches it automatically.
const res = await fetch('/auth/refresh', {
  method: 'POST',
  credentials: 'include',
});
```

If a feature needs to survive a full reload without a server-side session, that is a design change — raise it explicitly before touching token storage.
