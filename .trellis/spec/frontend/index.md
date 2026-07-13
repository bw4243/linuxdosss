# Frontend Development Guidelines

> Code-spec for the Web Admin SPA (`web_admin/frontend/`).

---

## Overview

The Web Admin frontend is a Vite + React 18 + TypeScript (strict) SPA served by the FastAPI backend at `web_admin/`. It was scaffolded by task `05-13-web-admin-ui-foundation-auth-pwa` and is extended by tasks UI-2 through UI-6.

Directory: `web_admin/frontend/`
Build output: `web_admin/frontend/dist/` (mounted by FastAPI in production)
Dev server: Vite on port 5173 with proxy to FastAPI on 8100

---

## Guidelines Index

| Guide | Description |
|-------|-------------|
| [Auth & Token Storage](./auth-token-storage.md) | Access/refresh token handling, login/refresh flow |
| [API Client](./api-client.md) | Unified fetch wrapper contract, error shape, refresh retry |
| [PWA & Service Worker](./pwa-service-worker.md) | SW cache exclusions, offline fallback |
| [Static Mount & SPA Fallback](./spa-fallback.md) | FastAPI integration contract |

---

## Core Conventions

- **Node**: ≥ 20 (see `.nvmrc`)
- **Package manager**: npm (committed `package-lock.json`)
- **TypeScript**: strict mode, `noUnusedLocals` + `noUnusedParameters` on
- **Routing**: `react-router-dom` v6 with `BrowserRouter`
- **Styles**: Plain CSS under `src/styles/`; no CSS-in-JS or heavy UI framework
- **Icons**: Emoji + SVG placeholders under `public/icons/`; no icon font
- **State**: React context for auth; feature pages own their own state

---

## Project Structure

```
web_admin/frontend/
├── index.html              SPA entry, loads /src/main.tsx
├── package.json            Scripts: dev/build/preview/lint/typecheck
├── tsconfig.json           Strict TS config
├── vite.config.ts          Dev proxy + PWA plugin
├── .eslintrc.cjs
├── public/
│   ├── manifest.json       PWA manifest
│   ├── offline.html        Offline fallback
│   └── icons/              App icons (SVG)
└── src/
    ├── main.tsx            Entry: BrowserRouter + AuthProvider + SW register
    ├── App.tsx             Top-level routes
    ├── api/                Unified API client (see api-client.md)
    ├── auth/               AuthProvider, PermissionGuard, LoginPage, roles
    ├── layout/             AppLayout, Sidebar, navigation config
    ├── pages/              Feature pages (one per route)
    ├── styles/global.css   Global styles
    └── sw.ts               Service worker source (workbox)
```

When adding a new feature page:
- Put the page under `src/pages/`
- Register it in `src/App.tsx` routes
- If it appears in the sidebar, add it to the correct **group** in `src/layout/navigation.ts` (`navGroups`), with the correct `minRole` and a 中文 `label` (keep proper nouns like CDKey / LLM in English)
- Prefer `navGroups`; `navItems` is the flat export (`navGroups.flatMap`) for tests/compat — do not hand-maintain a second list
- Wrap the route in `PermissionGuard` if it needs role enforcement stricter than viewer

---

## Layout shell (AppLayout / Sidebar)

- **Desktop collapse** persists in `localStorage` key `web-admin.sidebar.collapsed` (`'1'` / `'0'`); default expanded.
- **Narrow viewport** is `max-width: 768px`: drawer is off by default and **not** persisted; open via hamburger; close via overlay, nav link, or Escape.
- On media-query flip into mobile, force the drawer closed; on flip back to desktop, clear drawer/overlay and keep the stored desktop collapse.
- Mobile open state uses modifier `sidebar--drawer-open` / `app-layout--drawer-open`. Do **not** reuse `.sidebar--collapsed` as “drawer open” under the mobile media query (that was a layout bug).
- Sidebar skips empty groups after `hasMinRole` filtering.
- Shell tokens and layout styles live in `src/styles/global.css` (plain CSS only).

---

## List pagination (Hits / Audit / Messages)

- Prefer shared `src/components/Pagination.tsx` (`total` / `offset` / `limit` / `onChange`; optional `onLimitChange` with page sizes **20 / 50 / 100**, default **50**).
- Hits deep-links via URL query `offset` and `limit`. Audit/Messages keep offset in component state; **reset offset to 0** when filters change and a new search/load runs.
- List loading / empty / error UI should use `list-state` / `list-state--loading` / `list-state--empty` / `list-state--error` (see `global.css`).
- **API shapes** (do not assume bare arrays for messages):
  - `GET /watch/hits` → paginated hits (`total`/`offset`/`limit` + items field as today)
  - `GET /admin/audit-log` → `{ entries, total, limit, offset }`
  - `GET /me/messages` → `{ items, total, limit, offset }` (breaking vs historical array response; SPA-only consumer)

---

## Role Hierarchy

Roles are a 3-level hierarchy, defined in `src/auth/roles.ts`:

```typescript
type Role = 'viewer' | 'operator' | 'admin';
// hierarchy: viewer < operator < admin
hasMinRole(userRole, minRole)  // true if userRole >= minRole
```

This **must match** the backend `web_admin.auth.models.Role` enum. If the backend adds a new role, update both places.

---

## Language

- Code comments: English
- User-facing UI text: 简体中文 (matches backend audit log, existing GUI)
