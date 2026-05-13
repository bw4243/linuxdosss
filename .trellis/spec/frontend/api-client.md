# API Client

## Scenario: Unified fetch wrapper for Web Admin SPA

### 1. Scope / Trigger
- Trigger: Any code that talks to the FastAPI backend from the SPA. Do not call `fetch` directly in pages/components — route through `src/api/client.ts`.
- Use code-spec depth whenever adding new HTTP verbs, error cases, or modifying retry behavior.

### 2. Signatures

```typescript
// Low-level
apiRequest<T>(url: string, options?: RequestOptions): Promise<T>

// High-level convenience
api.get<T>(url, options?): Promise<T>
api.post<T>(url, body?, options?): Promise<T>
api.put<T>(url, body?, options?): Promise<T>
api.patch<T>(url, body?, options?): Promise<T>
api.delete<T>(url, options?): Promise<T>

// Token control
setAccessToken(token: string | null): void
getAccessToken(): string | null

// Error class
class ApiRequestError extends Error {
  status: number
  detail?: string
  requestId?: string
}

interface RequestOptions extends Omit<RequestInit, 'headers'> {
  headers?: Record<string, string>
  skipAuth?: boolean  // set true for /auth/login, /auth/refresh
}
```

### 3. Contracts

- **Headers automatically added**:
  - `Content-Type: application/json`
  - `Authorization: Bearer <token>` when `!skipAuth && accessToken`
  - `X-Request-ID: <crypto.randomUUID()>` on every request
- **Credentials**: `credentials: 'include'` on every fetch so the refresh HttpOnly cookie is sent where applicable.
- **Body serialization**: `body` arg is `JSON.stringify`'d when non-null. Pass `undefined` to omit.
- **204 No Content**: returns `undefined as T` without attempting `.json()`.
- **Error surface**: always throws `ApiRequestError` on non-2xx. The message is localized (zh-CN) and safe to render in UI:
  - 403 → "权限不足，无法执行此操作"
  - 5xx → `服务器错误 (status)：<detail>`
  - 401 after refresh failure → "登录已过期，请重新登录" and redirect
  - Other non-2xx → parsed `detail` / `message` field, falling back to `请求失败 (status)`
- **Refresh dedup**: a single in-flight refresh promise is shared across concurrent 401s (`refreshPromise` module variable).
- **No silent swallow**: all non-2xx responses throw; components decide how to render.

### 4. Validation & Error Matrix

| Case | Behavior |
|------|----------|
| 2xx JSON | Return parsed body as `T` |
| 204 | Return `undefined` |
| 401 + token present + refresh ok | Retry once with new token |
| 401 + token present + refresh fails | Clear token, redirect `/login`, throw `ApiRequestError(401)` |
| 401 + no token (or `skipAuth`) | Throw `ApiRequestError(401)` without retry |
| 403 | Throw `ApiRequestError(403, "权限不足…")` |
| 4xx JSON with `detail` | Throw `ApiRequestError(status, detail)` |
| 5xx | Throw `ApiRequestError(status, "服务器错误…")` |
| Non-JSON body | Use default message `请求失败 (status)` |

### 5. Good/Base/Bad Cases

- **Good**: `const rules = await api.get<Rule[]>('/watch/rules');` Component catches `ApiRequestError` and renders an inline alert.
- **Base**: 401 after long idle — client auto-refreshes and retries transparently; caller never sees the 401.
- **Bad**:
  - Calling `fetch` directly from a page: bypasses token injection, refresh retry, and error normalization.
  - Catching and swallowing `ApiRequestError` to fall back to mocked data: breaks audit trail and hides regressions.

### 6. Tests Required

- Unit: 401 + successful refresh → exactly one retry, original caller resolves.
- Unit: 401 + failed refresh → token cleared, `window.location.href` set to `/login`.
- Unit: Concurrent 401s → single `/auth/refresh` call (dedup).
- Unit: 403 → error message matches "权限不足…".
- Unit: 5xx with JSON `detail` → detail preserved on `ApiRequestError.detail`.

### 7. Wrong vs Correct

#### Wrong
```typescript
// Page-level fetch — bypasses auth, refresh, and error normalization.
const res = await fetch('/watch/rules');
const rules = await res.json();
```

#### Correct
```typescript
import { api, ApiRequestError } from '../api/client';

try {
  const rules = await api.get<Rule[]>('/watch/rules');
  // ...
} catch (err) {
  if (err instanceof ApiRequestError && err.status === 403) {
    // show permission-denied UI
  }
  throw err;
}
```
