# Static Mount & SPA Fallback

## Scenario: FastAPI serving the Web Admin SPA

### 1. Scope / Trigger
- Trigger: Any change to `web_admin/app.py::_mount_frontend`, `_BACKEND_PATH_PREFIXES`, or how static assets are served.
- Use code-spec depth because this sits at the backend/frontend boundary and a mistake either shadows API routes or 404s the SPA.

### 2. Signatures

Module: `web_admin/app.py`

```python
_BACKEND_PATH_PREFIXES: tuple[str, ...]  # prefixes the SPA fallback must NOT serve

def _mount_frontend(app: FastAPI) -> None: ...
```

Mounts:
- `/assets` → `StaticFiles(dist/assets/)` (Vite bundle)
- `/icons` → `StaticFiles(dist/icons/)`
- `GET /manifest.json` → `dist/manifest.json`
- `GET /sw.js` → `dist/sw.js`
- `GET /offline.html` → `dist/offline.html`

SPA fallback: a FastAPI `@app.exception_handler(404)` that serves `dist/index.html` for GET HTML navigation requests on non-backend paths.

### 3. Contracts

- **No-op when `dist/` doesn't exist.** Dev mode (no build) and most pytest runs from a clean checkout hit this path. The function returns immediately without registering any routes.
- **SPA fallback must NOT shadow backend routes.** It is implemented as a 404 exception handler (not a catch-all `/{path:path}` route) so it only runs after FastAPI has failed to route. This matters because:
  1. Dynamically-added test routes (`@client.app.get("/test-admin-only")`) must still match.
  2. Middleware-registered routes (e.g. metrics) must resolve normally.
  3. A typo'd API call to `/wach/rules` should return JSON 404, not the SPA.
- **Fallback only triggers for HTML navigation requests.** Guards:
  1. `request.method == "GET"` — non-GET 404s pass through unchanged.
  2. Path does not start with any entry in `_BACKEND_PATH_PREFIXES` (currently `/auth`, `/watch`, `/admin`, `/health`, `/metrics`).
  3. `Accept` header contains `text/html`, `application/xhtml+xml`, or `*/*`. API callers that send `Accept: application/json` still receive a JSON-compatible 404.
- **Backend prefix list is authoritative.** Adding a new top-level router (e.g. `/api`) requires adding its prefix here before the SPA can ship with that router present.

### 4. Validation & Error Matrix

| Request | Expected |
|---------|----------|
| `GET /dashboard` (exists only in SPA) + `Accept: text/html` | Serve `dist/index.html` |
| `GET /auth/login` from browser | Backend route handles normally |
| `GET /auth/foo-nonexistent` | 404 passes through (SPA does not hijack `/auth/*`) |
| `GET /watch/rules/xyz-missing` | Backend 404 JSON returned |
| `POST /dashboard` | 405/404 passes through (non-GET) |
| `GET /dashboard` with `Accept: application/json` | Plain 404, not SPA |
| `GET /assets/index-<hash>.js` | Served by `StaticFiles` mount |
| `GET /manifest.json` | Served by the dedicated route |
| No `dist/` directory | `_mount_frontend` is a no-op; all SPA URLs return normal 404 |

### 5. Good/Base/Bad Cases

- **Good**: User bookmarks `/watch`. Browser GETs `/watch` with `Accept: text/html`. `/watch` prefix is on the backend list → backend router handles it. Either it returns a real response or a 404 that passes through. The SPA's client-side router never needs to handle `/watch` as a top-level app route because the backend owns that prefix… *but wait* — `/watch` is also a navigation page. See Note below.
- **Note on `/watch` and `/admin`**: both are backend router prefixes AND SPA nav paths. The backend router wins for anything under `/watch/` (trailing content). A bare `GET /watch` that doesn't match a backend route returns 404 → falls through to the SPA fallback, which serves `index.html`. The SPA router then renders the Watch page. This is intentional and works because the backend never exposes a bare `GET /watch` — only sub-paths.
- **Base**: Dev mode (no `dist/`). User hits `http://127.0.0.1:8100/dashboard`. Backend returns plain 404. Developer instead uses Vite dev server on :5173 which proxies the backend.
- **Bad**: Using a `/{path:path}` catch-all route instead of a 404 handler. Dynamically-registered test routes get shadowed because the catch-all is registered earlier in routing order.

### 6. Tests Required

- `web_admin/tests/test_auth.py::test_role_enforcement` and `test_operator_role_access` dynamically register `/test-admin-only` etc. Both must still return 403 with the correct role, not the SPA's `index.html`. These passed after switching to the exception-handler approach.
- Any future test adding routes after app startup must continue to work — this is the regression canary for the SPA fallback contract.
- Build-time: `assert (web_admin/frontend/dist/index.html).is_file()` after `npm run build`.

### 7. Wrong vs Correct

#### Wrong
```python
# Catch-all route — registered BEFORE the user adds any later routes,
# so dynamically-added test routes (or late-mounted sub-apps) never match.
@app.api_route("/{path:path}", methods=["GET"], include_in_schema=False)
async def _spa_fallback(request: Request, path: str):
    ...
```

#### Correct
```python
from starlette.exceptions import HTTPException as StarletteHTTPException

@app.exception_handler(404)
async def _spa_fallback(request: Request, exc: StarletteHTTPException):
    if request.method != "GET":
        return HTMLResponse(status_code=404, content="Not Found")
    for prefix in _BACKEND_PATH_PREFIXES:
        if request.url.path.startswith(prefix):
            return HTMLResponse(status_code=404, content="Not Found")
    accept = request.headers.get("accept", "")
    if ("text/html" not in accept
            and "application/xhtml+xml" not in accept
            and "*/*" not in accept):
        return HTMLResponse(status_code=404, content="Not Found")
    if index_html.is_file():
        return FileResponse(index_html, media_type="text/html")
    return HTMLResponse(status_code=404, content="Frontend not built")
```

The exception-handler form only runs after FastAPI has exhausted its router, so it never shadows valid backend routes.
