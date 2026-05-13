# PWA & Service Worker

## Scenario: Service worker cache boundaries

### 1. Scope / Trigger
- Trigger: Any change to `vite.config.ts` (VitePWA plugin), `src/sw.ts`, `public/manifest.json`, or the service-worker registration in `src/main.tsx`.
- Use code-spec depth because the SW runs outside the React tree and a misconfigured cache can silently serve stale or sensitive data.

### 2. Signatures

- Generated service worker: `/sw.js` (emitted by `vite-plugin-pwa` using workbox from `src/sw.ts`)
- Manifest: `/manifest.json` (from `public/manifest.json`)
- Offline fallback: `/offline.html` (from `public/offline.html`)
- Register hook: `navigator.serviceWorker.register('/sw.js')` in `src/main.tsx`

### 3. Contracts

The service worker's job is to cache the **static shell only** (JS, CSS, HTML, icons, manifest). API responses must never be cached.

- `vite.config.ts` VitePWA config:
  - `registerType: 'autoUpdate'` — new SW activates on next load
  - `workbox.globPatterns: ['**/*.{js,css,html,svg,png,ico,woff2}']` — only static assets precached
  - `workbox.navigateFallback: '/index.html'` — SPA fallback for navigation requests
  - `workbox.navigateFallbackDenylist` MUST include all backend prefixes:
    - `/^\/api\//`
    - `/^\/auth\//`
    - `/^\/admin\//`
    - `/^\/watch\//`
    - `/^\/health/`
    - `/^\/metrics/`
  - `workbox.runtimeCaching: []` — no runtime caching by default; if added, must exclude backend paths
- `src/sw.ts` additionally:
  - `precacheAndRoute(self.__WB_MANIFEST)` — workbox precache injection point
  - `NavigationRoute` with the same denylist (defense in depth)
  - `fetch` handler on navigation requests falls back to `/offline.html` when offline
  - `self.skipWaiting()` + `clients.claim()` so updates take effect without a second reload
- `public/manifest.json`:
  - `name`, `short_name`, `start_url: "/"`, `display: "standalone"`
  - `theme_color` must match `<meta name="theme-color">` in `index.html`
  - Icons: at least 192px and 512px (SVG is fine as a placeholder)

### 4. Validation & Error Matrix

| Case | Expected behavior |
|------|-------------------|
| Online, visit `/dashboard` | Navigation served from network; shell assets from precache |
| Offline, visit `/dashboard` | Navigation falls back to `/offline.html` |
| Online, `GET /watch/rules` | Always hits network; never cached |
| Online, `GET /auth/me` with no SW ever interfering | Always hits network |
| SW updated | Old clients continue with old shell until reload; new shell activates on next load |

### 5. Good/Base/Bad Cases

- **Good**: A new deploy changes `index-<hash>.js`. Workbox updates the precache; users on the old SW get the new shell on reload. API calls continue to go straight to FastAPI.
- **Base**: User goes offline mid-session. Navigation to an unvisited route serves `/offline.html`. API calls fail with network error — caller renders an inline alert via `ApiRequestError`.
- **Bad**:
  - Adding `/auth/me` to runtime cache so the page loads faster offline — leaks the user's role/identity into the cache, makes logout incomplete, and causes stale data across sessions.
  - Omitting `/watch/` from the denylist — the SW serves stale rule/hit data after a rule edit.

### 6. Tests Required

- Build-time: grep `dist/sw.js` for every denylist regex (`\/api\/`, `\/auth\/`, `\/admin\/`, `\/watch\/`, `\/health`, `\/metrics`). All six must be present.
- Manual: DevTools → Application → Service Workers → check precache matches `globPatterns`; no runtime cache entries for `/auth`/`/watch`/`/admin` after normal navigation.

### 7. Wrong vs Correct

#### Wrong
```typescript
// In vite.config.ts — caches API responses, leaks auth state, causes stale data.
workbox: {
  runtimeCaching: [
    {
      urlPattern: /^\/watch\/.*/,
      handler: 'NetworkFirst',
      options: { cacheName: 'watch-api' },
    },
  ],
}
```

#### Correct
```typescript
workbox: {
  globPatterns: ['**/*.{js,css,html,svg,png,ico,woff2}'],
  navigateFallback: '/index.html',
  navigateFallbackDenylist: [
    /^\/api\//,
    /^\/auth\//,
    /^\/admin\//,
    /^\/watch\//,
    /^\/health/,
    /^\/metrics/,
  ],
  runtimeCaching: [],
}
```

If a specific backend endpoint truly needs caching (e.g., a public read-only asset), add it as a narrow `runtimeCaching` rule with an explicit `cacheName` and `expiration`. Never use a broad prefix.
