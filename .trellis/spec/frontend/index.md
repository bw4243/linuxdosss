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
- If it appears in the sidebar, add it to `src/layout/navigation.ts` with the correct `minRole`
- Wrap the route in `PermissionGuard` if it needs role enforcement stricter than viewer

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
