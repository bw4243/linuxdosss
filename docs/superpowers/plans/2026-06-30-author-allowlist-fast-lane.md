# Author Allowlist Fast Lane Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Web Admin maintained Linux.do author allowlist whose hits bypass all ordinary watch filters and LLM review while reusing existing watch hit, dedup, and push lifecycle.

**Architecture:** Add a dedicated allowlist store/API/page plus a watch-runtime fast lane that runs immediately after source topic fetch. Remote user validation resolves canonical `username + user_id` before persistence; scan-time matching prioritizes `user_id` and falls back to normalized username. The fast lane records hits through existing `watch_items`, `watch_hits`, `Deduplicator`, and `PushStrategy` without invoking keyword scoring, enrichment, experiments, or semantic review.

**Tech Stack:** Python 3, SQLite migrations, FastAPI/Pydantic, pytest, React/Vite/TypeScript, existing Web Admin auth/RBAC, existing watch runtime and push services.

---

## File Structure

- Create `ai_comment_core/migrations/026_add_watch_author_allowlist.sql`: durable allowlist table.
- Create `ai_comment_core/migrations/026_add_watch_author_allowlist_rollback.sql`: rollback table removal.
- Modify `content_watch/store.py`: dataclass-like row helpers and CRUD methods for allowlist entries.
- Create `content_watch/author_allowlist.py`: pure scan-time matching and system-rule construction.
- Create `content_watch/user_resolver.py`: Linux.do user identity validation service.
- Modify `watch_runtime/ticks.py`: invoke fast lane per source before normal rule persistence.
- Modify `web_admin/routers/watch.py`: allowlist schemas and routes.
- Modify `web_admin/frontend/src/types/authorAllowlist.ts`: frontend types.
- Create `web_admin/frontend/src/pages/AuthorAllowlistPage.tsx`: management page.
- Modify `web_admin/frontend/src/App.tsx`: route wiring.
- Modify `web_admin/frontend/src/layout/navigation.ts`: sidebar entry.
- Modify hit display helpers where rule names are rendered in `web_admin/routers/watch.py` hit list and hit detail responses.
- Add/modify tests under `content_watch/tests/`, `watch_runtime/tests/`, `web_admin/tests/`, and `web_admin/frontend/src/pages/__tests__/`.

---

### Task 1: Migration And Store CRUD

**Files:**
- Create: `ai_comment_core/migrations/026_add_watch_author_allowlist.sql`
- Create: `ai_comment_core/migrations/026_add_watch_author_allowlist_rollback.sql`
- Modify: `content_watch/store.py`
- Test: `content_watch/tests/test_store_migration.py`
- Test: `content_watch/tests/test_store.py`

- [ ] **Step 1: Write failing migration tests**

Add these tests to `content_watch/tests/test_store_migration.py` near the existing watch table checks:

```python
def test_watch_author_allowlist_table_exists(self) -> None:
    with _migrated_connection() as conn:
        cols = _table_columns(conn, "watch_author_allowlist")
        for required in {
            "id",
            "username",
            "username_normalized",
            "user_id",
            "enabled",
            "note",
            "created_at",
            "updated_at",
            "last_verified_at",
        }:
            self.assertIn(required, cols)


def test_watch_author_allowlist_unique_identity(self) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _migrated_connection() as conn:
        conn.execute(
            """
            INSERT INTO watch_author_allowlist
              (username, username_normalized, user_id, enabled, note,
               created_at, updated_at, last_verified_at)
            VALUES (?, ?, ?, 1, '', ?, ?, ?)
            """,
            ("Alice", "alice", 42, now, now, now),
        )
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO watch_author_allowlist
                  (username, username_normalized, user_id, enabled, note,
                   created_at, updated_at, last_verified_at)
                VALUES (?, ?, ?, 1, '', ?, ?, ?)
                """,
                ("alice2", "alice2", 42, now, now, now),
            )
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO watch_author_allowlist
                  (username, username_normalized, user_id, enabled, note,
                   created_at, updated_at, last_verified_at)
                VALUES (?, ?, ?, 1, '', ?, ?, ?)
                """,
                ("ALICE", "alice", 43, now, now, now),
            )
```

Add imports if missing:

```python
import sqlite3
from datetime import datetime, timezone
```

- [ ] **Step 2: Run migration tests and verify failure**

Run: `pytest content_watch/tests/test_store_migration.py -q`

Expected: failures mention missing table `watch_author_allowlist`.

- [ ] **Step 3: Add migration SQL**

Create `ai_comment_core/migrations/026_add_watch_author_allowlist.sql`:

```sql
-- Migration: 026_add_watch_author_allowlist.sql
-- Description: Verified author allowlist for watch fast-lane notifications.

CREATE TABLE IF NOT EXISTS watch_author_allowlist (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL,
  username_normalized TEXT NOT NULL,
  user_id INTEGER NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1,
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  last_verified_at TEXT NOT NULL,
  UNIQUE (user_id),
  UNIQUE (username_normalized)
);

CREATE INDEX IF NOT EXISTS idx_watch_author_allowlist_enabled
  ON watch_author_allowlist(enabled, user_id)
  WHERE enabled = 1;
```

Create `ai_comment_core/migrations/026_add_watch_author_allowlist_rollback.sql`:

```sql
DROP TABLE IF EXISTS watch_author_allowlist;
```

- [ ] **Step 4: Add store tests**

Add to `content_watch/tests/test_store.py`:

```python
def test_author_allowlist_crud_round_trip(self):
    now = datetime.now(timezone.utc)

    entry_id = self.store.upsert_author_allowlist_entry(
        username="Alice",
        user_id=42,
        enabled=True,
        note="core maintainer",
        verified_at=now,
    )

    rows = self.store.list_author_allowlist_entries()
    assert len(rows) == 1
    assert rows[0]["id"] == entry_id
    assert rows[0]["username"] == "Alice"
    assert rows[0]["username_normalized"] == "alice"
    assert rows[0]["user_id"] == 42
    assert rows[0]["enabled"] is True
    assert rows[0]["note"] == "core maintainer"

    self.store.update_author_allowlist_entry(
        entry_id,
        username="AliceNew",
        user_id=42,
        enabled=False,
        note="renamed",
        verified_at=now,
    )

    updated = self.store.get_author_allowlist_entry(entry_id)
    assert updated is not None
    assert updated["username"] == "AliceNew"
    assert updated["username_normalized"] == "alicenew"
    assert updated["enabled"] is False
    assert updated["note"] == "renamed"

    assert self.store.delete_author_allowlist_entry(entry_id) is True
    assert self.store.get_author_allowlist_entry(entry_id) is None


def test_author_allowlist_enabled_only(self):
    now = datetime.now(timezone.utc)
    self.store.upsert_author_allowlist_entry(
        username="Alice",
        user_id=42,
        enabled=True,
        note="",
        verified_at=now,
    )
    self.store.upsert_author_allowlist_entry(
        username="Bob",
        user_id=43,
        enabled=False,
        note="",
        verified_at=now,
    )

    rows = self.store.list_author_allowlist_entries(enabled_only=True)

    assert [row["username"] for row in rows] == ["Alice"]
```

Add imports if missing:

```python
from datetime import datetime, timezone
```

- [ ] **Step 5: Run store tests and verify failure**

Run: `pytest content_watch/tests/test_store.py -q`

Expected: failures mention missing `upsert_author_allowlist_entry`.

- [ ] **Step 6: Implement store CRUD**

In `content_watch/store.py`, add helper near JSON/datetime helpers:

```python
def _normalize_username(username: str) -> str:
    return str(username or "").strip().casefold()
```

Add methods to `WatchStore`:

```python
def upsert_author_allowlist_entry(
    self,
    *,
    username: str,
    user_id: int,
    enabled: bool = True,
    note: str = "",
    verified_at: Optional[datetime] = None,
) -> int:
    clean_username = str(username or "").strip()
    normalized = _normalize_username(clean_username)
    if not clean_username:
        raise WatchStoreError("username is required")
    if int(user_id) <= 0:
        raise WatchStoreError("user_id must be positive")
    now = datetime.now(tz=timezone.utc)
    verified = verified_at or now
    with self._txn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO watch_author_allowlist
              (username, username_normalized, user_id, enabled, note,
               created_at, updated_at, last_verified_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username=excluded.username,
                username_normalized=excluded.username_normalized,
                enabled=excluded.enabled,
                note=excluded.note,
                updated_at=excluded.updated_at,
                last_verified_at=excluded.last_verified_at
            """,
            (
                clean_username,
                normalized,
                int(user_id),
                1 if enabled else 0,
                str(note or ""),
                _iso(now),
                _iso(now),
                _iso(verified),
            ),
        )
        row = conn.execute(
            "SELECT id FROM watch_author_allowlist WHERE user_id = ?",
            (int(user_id),),
        ).fetchone()
        if row is None:
            raise WatchStoreError("author allowlist upsert did not return a row")
        return int(row["id"])

def update_author_allowlist_entry(
    self,
    entry_id: int,
    *,
    username: Optional[str] = None,
    user_id: Optional[int] = None,
    enabled: Optional[bool] = None,
    note: Optional[str] = None,
    verified_at: Optional[datetime] = None,
) -> bool:
    existing = self.get_author_allowlist_entry(entry_id)
    if existing is None:
        return False
    next_username = str(username if username is not None else existing["username"]).strip()
    next_user_id = int(user_id if user_id is not None else existing["user_id"])
    next_enabled = bool(enabled if enabled is not None else existing["enabled"])
    next_note = str(note if note is not None else existing["note"])
    next_verified = verified_at or _parse_iso_required(existing["last_verified_at"])
    if not next_username:
        raise WatchStoreError("username is required")
    if next_user_id <= 0:
        raise WatchStoreError("user_id must be positive")
    with self._txn() as conn:
        cursor = conn.execute(
            """
            UPDATE watch_author_allowlist
               SET username = ?,
                   username_normalized = ?,
                   user_id = ?,
                   enabled = ?,
                   note = ?,
                   updated_at = ?,
                   last_verified_at = ?
             WHERE id = ?
            """,
            (
                next_username,
                _normalize_username(next_username),
                next_user_id,
                1 if next_enabled else 0,
                next_note,
                _iso(datetime.now(tz=timezone.utc)),
                _iso(next_verified),
                int(entry_id),
            ),
        )
    return cursor.rowcount > 0

def list_author_allowlist_entries(self, *, enabled_only: bool = False) -> List[dict]:
    sql = "SELECT * FROM watch_author_allowlist"
    params: tuple = ()
    if enabled_only:
        sql += " WHERE enabled = 1"
    sql += " ORDER BY enabled DESC, username_normalized ASC"
    with self._lock:
        rows = self._conn.execute(sql, params).fetchall()
    return [self._row_to_author_allowlist_entry(row) for row in rows]

def get_author_allowlist_entry(self, entry_id: int) -> Optional[dict]:
    with self._lock:
        row = self._conn.execute(
            "SELECT * FROM watch_author_allowlist WHERE id = ?",
            (int(entry_id),),
        ).fetchone()
    return self._row_to_author_allowlist_entry(row) if row else None

def delete_author_allowlist_entry(self, entry_id: int) -> bool:
    with self._txn() as conn:
        cursor = conn.execute(
            "DELETE FROM watch_author_allowlist WHERE id = ?",
            (int(entry_id),),
        )
    return cursor.rowcount > 0

@staticmethod
def _row_to_author_allowlist_entry(row: sqlite3.Row) -> dict:
    return {
        "id": int(row["id"]),
        "username": row["username"],
        "username_normalized": row["username_normalized"],
        "user_id": int(row["user_id"]),
        "enabled": bool(row["enabled"]),
        "note": row["note"] or "",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "last_verified_at": row["last_verified_at"],
    }
```

Also add the `watch_author_allowlist` DDL block to `_bootstrap_in_memory()` so `WatchStore(":memory:")` tests share the same schema.

- [ ] **Step 7: Run tests and commit**

Run:

```bash
pytest content_watch/tests/test_store_migration.py content_watch/tests/test_store.py -q
```

Expected: PASS.

Commit:

```bash
git add ai_comment_core/migrations/026_add_watch_author_allowlist.sql ai_comment_core/migrations/026_add_watch_author_allowlist_rollback.sql content_watch/store.py content_watch/tests/test_store_migration.py content_watch/tests/test_store.py
git commit -m "feat(watch): add author allowlist storage"
```

---

### Task 2: User Resolution Service

**Files:**
- Create: `content_watch/user_resolver.py`
- Test: `content_watch/tests/test_user_resolver.py`

- [ ] **Step 1: Write failing resolver tests**

Create `content_watch/tests/test_user_resolver.py`:

```python
from __future__ import annotations

import pytest

from content_watch.user_resolver import (
    ResolveUserError,
    ResolvedUser,
    LinuxDoUserResolver,
)


class _Response:
    def __init__(self, status_code: int, payload=None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if isinstance(self._payload, BaseException):
            raise self._payload
        return self._payload


class _Client:
    base_url = "https://linux.do"

    def __init__(self, response) -> None:
        self.response = response
        self.calls = []

    def _make_request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.response


def test_resolve_username_success() -> None:
    client = _Client(_Response(200, {"user": {"id": 42, "username": "Alice"}}))
    resolver = LinuxDoUserResolver(client)

    result = resolver.resolve(username="alice")

    assert result == ResolvedUser(username="Alice", user_id=42)
    assert client.calls[0][0] == "GET"
    assert client.calls[0][1] == "https://linux.do/u/alice.json"


def test_resolve_username_and_id_mismatch_fails() -> None:
    client = _Client(_Response(200, {"user": {"id": 42, "username": "Alice"}}))
    resolver = LinuxDoUserResolver(client)

    with pytest.raises(ResolveUserError, match="does not match"):
        resolver.resolve(username="alice", user_id=43)


def test_resolve_nonexistent_user_fails() -> None:
    resolver = LinuxDoUserResolver(_Client(_Response(404, {"errors": ["not found"]})))

    with pytest.raises(ResolveUserError, match="not found"):
        resolver.resolve(username="missing")


def test_resolve_cloudflare_or_auth_failure_fails_closed() -> None:
    resolver = LinuxDoUserResolver(_Client(_Response(403, text="challenge")))

    with pytest.raises(ResolveUserError, match="Unable to verify"):
        resolver.resolve(username="alice")


def test_resolve_user_id_only_requires_username() -> None:
    resolver = LinuxDoUserResolver(_Client(_Response(200, {"user": {"id": 42}})))

    with pytest.raises(ResolveUserError, match="username is required"):
        resolver.resolve(user_id=42)
```

- [ ] **Step 2: Run resolver tests and verify failure**

Run: `pytest content_watch/tests/test_user_resolver.py -q`

Expected: import failure for `content_watch.user_resolver`.

- [ ] **Step 3: Implement resolver**

Create `content_watch/user_resolver.py`:

```python
"""Linux.do user identity resolution for watch author allowlist."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from urllib.parse import quote


class ResolveUserError(ValueError):
    """Raised when a Linux.do user identity cannot be verified."""


@dataclass(frozen=True)
class ResolvedUser:
    username: str
    user_id: int


class LinuxDoUserResolver:
    """Resolve and validate Linux.do username/user_id pairs."""

    def __init__(self, api_client) -> None:
        self._api_client = api_client

    def resolve(
        self,
        *,
        username: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> ResolvedUser:
        clean_username = (username or "").strip()
        clean_user_id = int(user_id) if user_id is not None else None

        if not clean_username:
            raise ResolveUserError("username is required for Linux.do user verification")
        if clean_user_id is not None and clean_user_id <= 0:
            raise ResolveUserError("user_id must be positive")

        resolved = self._resolve_by_username(clean_username)
        if clean_user_id is not None and resolved.user_id != clean_user_id:
            raise ResolveUserError(
                f"username {resolved.username!r} resolves to user_id={resolved.user_id}, "
                f"which does not match supplied user_id={clean_user_id}"
            )
        return resolved

    def _resolve_by_username(self, username: str) -> ResolvedUser:
        base = str(getattr(self._api_client, "base_url", "https://linux.do")).rstrip("/")
        url = f"{base}/u/{quote(username, safe='')}.json"
        try:
            response = self._api_client._make_request(
                "GET",
                url,
                header_flow="api_json",
                headers={"Referer": base, "Origin": base},
            )
        except Exception as exc:  # noqa: BLE001 - fail closed for trusted allowlist
            raise ResolveUserError(f"Unable to verify Linux.do user: {exc}") from exc

        status_code = int(getattr(response, "status_code", 0) or 0)
        if status_code == 404:
            raise ResolveUserError(f"Linux.do user {username!r} was not found")
        if status_code in {401, 403, 429} or status_code >= 500:
            raise ResolveUserError(
                f"Unable to verify Linux.do user {username!r}; status={status_code}"
            )
        if status_code != 200:
            raise ResolveUserError(
                f"Unable to verify Linux.do user {username!r}; status={status_code}"
            )

        try:
            payload = response.json()
        except Exception as exc:  # noqa: BLE001
            raise ResolveUserError("Unable to parse Linux.do user verification response") from exc

        user = payload.get("user") if isinstance(payload, dict) else None
        if not isinstance(user, dict):
            raise ResolveUserError("Linux.do user verification response missing user object")
        resolved_username = str(user.get("username") or "").strip()
        try:
            resolved_user_id = int(user.get("id") or 0)
        except (TypeError, ValueError) as exc:
            raise ResolveUserError("Linux.do user verification response has invalid user id") from exc
        if not resolved_username or resolved_user_id <= 0:
            raise ResolveUserError("Linux.do user verification response is incomplete")
        return ResolvedUser(username=resolved_username, user_id=resolved_user_id)


__all__ = ["ResolveUserError", "ResolvedUser", "LinuxDoUserResolver"]
```

- [ ] **Step 4: Run resolver tests and commit**

Run: `pytest content_watch/tests/test_user_resolver.py -q`

Expected: PASS.

Commit:

```bash
git add content_watch/user_resolver.py content_watch/tests/test_user_resolver.py
git commit -m "feat(watch): add linuxdo user resolver"
```

---

### Task 3: Allowlist API Routes

**Files:**
- Modify: `web_admin/routers/watch.py`
- Test: `web_admin/tests/test_watch_api.py`

- [ ] **Step 1: Write failing API tests**

Add dataclass and fake store setup in `web_admin/tests/test_watch_api.py`:

```python
@dataclass(frozen=True)
class FakeAllowlistEntry:
    id: int = 1
    username: str = "Alice"
    username_normalized: str = "alice"
    user_id: int = 42
    enabled: bool = True
    note: str = "trusted"
    created_at: str = "2026-06-30T00:00:00+00:00"
    updated_at: str = "2026-06-30T00:00:00+00:00"
    last_verified_at: str = "2026-06-30T00:00:00+00:00"
```

Update `_make_mock_assembly()`:

```python
store.list_author_allowlist_entries.return_value = [
    {
        "id": 1,
        "username": "Alice",
        "username_normalized": "alice",
        "user_id": 42,
        "enabled": True,
        "note": "trusted",
        "created_at": "2026-06-30T00:00:00+00:00",
        "updated_at": "2026-06-30T00:00:00+00:00",
        "last_verified_at": "2026-06-30T00:00:00+00:00",
    }
]
store.upsert_author_allowlist_entry.return_value = 1
store.get_author_allowlist_entry.return_value = store.list_author_allowlist_entries.return_value[0]
store.update_author_allowlist_entry.return_value = True
store.delete_author_allowlist_entry.return_value = True
```

Add tests:

```python
class TestAuthorAllowlistAPI:
    def test_list_author_allowlist_as_viewer(self, client, viewer_token):
        resp = client.get("/watch/author-allowlist", headers=_auth(viewer_token))

        assert resp.status_code == 200
        assert resp.json()[0]["username"] == "Alice"
        assert resp.json()[0]["user_id"] == 42

    def test_create_author_allowlist_as_operator(self, client, operator_token, mock_assembly):
        with patch("web_admin.routers.watch._resolve_author_allowlist_user") as resolver:
            resolver.return_value = ("Alice", 42, "2026-06-30T00:00:00+00:00")
            resp = client.post(
                "/watch/author-allowlist",
                json={"username": "alice", "note": "trusted", "enabled": True},
                headers=_auth(operator_token),
            )

        assert resp.status_code == 201
        mock_assembly.store().upsert_author_allowlist_entry.assert_called_once()

    def test_create_author_allowlist_as_viewer_forbidden(self, client, viewer_token):
        resp = client.post(
            "/watch/author-allowlist",
            json={"username": "alice"},
            headers=_auth(viewer_token),
        )

        assert resp.status_code == 403

    def test_resolve_author_allowlist_identity(self, client, operator_token):
        with patch("web_admin.routers.watch._resolve_author_allowlist_user") as resolver:
            resolver.return_value = ("Alice", 42, "2026-06-30T00:00:00+00:00")
            resp = client.post(
                "/watch/author-allowlist/resolve",
                json={"username": "alice", "user_id": 42},
                headers=_auth(operator_token),
            )

        assert resp.status_code == 200
        assert resp.json()["username"] == "Alice"
        assert resp.json()["user_id"] == 42

    def test_delete_author_allowlist_as_operator(self, client, operator_token, mock_assembly):
        resp = client.delete("/watch/author-allowlist/1", headers=_auth(operator_token))

        assert resp.status_code == 204
        mock_assembly.store().delete_author_allowlist_entry.assert_called_once_with(1)
```

- [ ] **Step 2: Run API tests and verify failure**

Run: `pytest web_admin/tests/test_watch_api.py -q`

Expected: 404 for `/watch/author-allowlist`.

- [ ] **Step 3: Implement schemas and helper**

In `web_admin/routers/watch.py`, add schemas near other Pydantic schemas:

```python
class AuthorAllowlistResolveRequest(BaseModel):
    username: Optional[str] = None
    user_id: Optional[int] = Field(default=None, ge=1)


class AuthorAllowlistCreate(AuthorAllowlistResolveRequest):
    enabled: bool = True
    note: str = ""


class AuthorAllowlistUpdate(BaseModel):
    username: Optional[str] = None
    user_id: Optional[int] = Field(default=None, ge=1)
    enabled: Optional[bool] = None
    note: Optional[str] = None


class AuthorAllowlistResponse(BaseModel):
    id: int
    username: str
    username_normalized: str
    user_id: int
    enabled: bool
    note: str = ""
    created_at: str
    updated_at: str
    last_verified_at: str


class AuthorAllowlistResolveResponse(BaseModel):
    username: str
    user_id: int
    verified_at: str
```

Add helper:

```python
def _author_allowlist_row_to_response(row: dict) -> AuthorAllowlistResponse:
    return AuthorAllowlistResponse(**row)


def _resolve_author_allowlist_user(
    request: Request,
    *,
    username: Optional[str],
    user_id: Optional[int],
) -> tuple[str, int, str]:
    from datetime import datetime, timezone
    from content_watch.user_resolver import LinuxDoUserResolver, ResolveUserError

    assembly = _get_assembly(request)
    runtime = assembly.runtime()
    api_client = runtime.get("api_client")
    if api_client is None:
        raise HTTPException(status_code=503, detail="Linux.do API client unavailable")
    try:
        resolved = LinuxDoUserResolver(api_client).resolve(
            username=username,
            user_id=user_id,
        )
    except ResolveUserError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return resolved.username, resolved.user_id, datetime.now(tz=timezone.utc).isoformat()
```

- [ ] **Step 4: Implement routes**

Add routes before `/rules/{name}` routes:

```python
@router.get("/author-allowlist", response_model=list[AuthorAllowlistResponse])
def list_author_allowlist(request: Request, user: User = Depends(_read_dep)):
    rows = _get_assembly(request).store().list_author_allowlist_entries()
    return [_author_allowlist_row_to_response(row) for row in rows]


@router.post("/author-allowlist/resolve", response_model=AuthorAllowlistResolveResponse)
def resolve_author_allowlist_identity(
    body: AuthorAllowlistResolveRequest,
    request: Request,
    user: User = Depends(_write_dep),
):
    username, user_id, verified_at = _resolve_author_allowlist_user(
        request,
        username=body.username,
        user_id=body.user_id,
    )
    return AuthorAllowlistResolveResponse(
        username=username,
        user_id=user_id,
        verified_at=verified_at,
    )


@router.post(
    "/author-allowlist",
    response_model=AuthorAllowlistResponse,
    status_code=201,
)
def create_author_allowlist_entry(
    body: AuthorAllowlistCreate,
    request: Request,
    user: User = Depends(_write_dep),
):
    from datetime import datetime

    username, user_id, verified_at = _resolve_author_allowlist_user(
        request,
        username=body.username,
        user_id=body.user_id,
    )
    store = _get_assembly(request).store()
    entry_id = store.upsert_author_allowlist_entry(
        username=username,
        user_id=user_id,
        enabled=body.enabled,
        note=body.note,
        verified_at=datetime.fromisoformat(verified_at),
    )
    row = store.get_author_allowlist_entry(entry_id)
    if row is None:
        raise HTTPException(status_code=500, detail="author allowlist entry missing after create")
    return _author_allowlist_row_to_response(row)


@router.patch("/author-allowlist/{entry_id}", response_model=AuthorAllowlistResponse)
def update_author_allowlist_entry(
    entry_id: int,
    body: AuthorAllowlistUpdate,
    request: Request,
    user: User = Depends(_write_dep),
):
    from datetime import datetime

    store = _get_assembly(request).store()
    existing = store.get_author_allowlist_entry(entry_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="author allowlist entry not found")
    identity_changed = body.username is not None or body.user_id is not None
    verified_at = None
    username = body.username
    user_id = body.user_id
    if identity_changed:
        username, user_id, verified_raw = _resolve_author_allowlist_user(
            request,
            username=body.username if body.username is not None else existing["username"],
            user_id=body.user_id if body.user_id is not None else existing["user_id"],
        )
        verified_at = datetime.fromisoformat(verified_raw)
    updated = store.update_author_allowlist_entry(
        entry_id,
        username=username,
        user_id=user_id,
        enabled=body.enabled,
        note=body.note,
        verified_at=verified_at,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="author allowlist entry not found")
    row = store.get_author_allowlist_entry(entry_id)
    if row is None:
        raise HTTPException(status_code=500, detail="author allowlist entry missing after update")
    return _author_allowlist_row_to_response(row)


@router.delete("/author-allowlist/{entry_id}", status_code=204)
def delete_author_allowlist_entry(
    entry_id: int,
    request: Request,
    user: User = Depends(_write_dep),
):
    deleted = _get_assembly(request).store().delete_author_allowlist_entry(entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="author allowlist entry not found")
```

- [ ] **Step 5: Run API tests and commit**

Run: `pytest web_admin/tests/test_watch_api.py -q`

Expected: PASS.

Commit:

```bash
git add web_admin/routers/watch.py web_admin/tests/test_watch_api.py
git commit -m "feat(web-admin): add author allowlist api"
```

---

### Task 4: Pure Fast Lane Matching

**Files:**
- Create: `content_watch/author_allowlist.py`
- Test: `content_watch/tests/test_author_allowlist.py`

- [ ] **Step 1: Write failing pure-function tests**

Create `content_watch/tests/test_author_allowlist.py`:

```python
from __future__ import annotations

from datetime import datetime, timezone

from content_watch.author_allowlist import (
    build_author_allowlist_matches,
    system_rule_for_author_entry,
)
from content_watch.models import WatchItem


def _item(author: str) -> WatchItem:
    return WatchItem(
        topic_id=123,
        source_key="latest",
        title="hello",
        url="https://linux.do/t/123",
        author=author,
        created_at=datetime.now(tz=timezone.utc),
    )


def _entry(**overrides):
    base = {
        "id": 7,
        "username": "Alice",
        "username_normalized": "alice",
        "user_id": 42,
        "enabled": True,
        "note": "",
        "created_at": "2026-06-30T00:00:00+00:00",
        "updated_at": "2026-06-30T00:00:00+00:00",
        "last_verified_at": "2026-06-30T00:00:00+00:00",
    }
    base.update(overrides)
    return base


def test_matches_numeric_author_user_id() -> None:
    matches = build_author_allowlist_matches([_item("42")], [_entry()])

    assert len(matches) == 1
    assert matches[0].entry["username"] == "Alice"
    assert matches[0].reason == "作者关注名单: Alice#42"


def test_matches_username_case_insensitive() -> None:
    matches = build_author_allowlist_matches([_item("ALICE")], [_entry()])

    assert len(matches) == 1


def test_disabled_entries_do_not_match() -> None:
    matches = build_author_allowlist_matches([_item("42")], [_entry(enabled=False)])

    assert matches == ()


def test_system_rule_is_stable_for_user_id() -> None:
    before = system_rule_for_author_entry(_entry(username="Alice"))
    after = system_rule_for_author_entry(_entry(username="AliceNew"))

    assert before.name == after.name
    assert before.include_keywords == ("author_allowlist_user_id:42",)
```

- [ ] **Step 2: Run tests and verify failure**

Run: `pytest content_watch/tests/test_author_allowlist.py -q`

Expected: import failure for `content_watch.author_allowlist`.

- [ ] **Step 3: Implement pure matching module**

Create `content_watch/author_allowlist.py`:

```python
"""Author allowlist matching for watch fast-lane notifications."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from content_watch.models import WatchItem, WatchRule


@dataclass(frozen=True)
class AuthorAllowlistMatch:
    item: WatchItem
    entry: Mapping
    reason: str


def _normalize_username(value: str) -> str:
    return str(value or "").strip().casefold()


def system_rule_for_author_entry(entry: Mapping) -> WatchRule:
    user_id = int(entry["user_id"])
    return WatchRule(
        name=f"__author_allowlist__:{user_id}",
        enabled=True,
        source_expr="latest",
        include_keywords=(f"author_allowlist_user_id:{user_id}",),
        threshold=1.0,
        weight=1.0,
    )


def build_author_allowlist_matches(
    items: Sequence[WatchItem],
    entries: Sequence[Mapping],
) -> tuple[AuthorAllowlistMatch, ...]:
    by_user_id = {}
    by_username = {}
    for entry in entries:
        if not bool(entry.get("enabled", True)):
            continue
        try:
            user_id = int(entry["user_id"])
        except (KeyError, TypeError, ValueError):
            continue
        if user_id > 0:
            by_user_id[user_id] = entry
        username_norm = _normalize_username(str(entry.get("username_normalized") or entry.get("username") or ""))
        if username_norm:
            by_username[username_norm] = entry

    matches: list[AuthorAllowlistMatch] = []
    for item in items:
        raw_author = str(item.author or "").strip()
        if not raw_author:
            continue
        entry = None
        if raw_author.isdigit():
            entry = by_user_id.get(int(raw_author))
        if entry is None:
            entry = by_username.get(_normalize_username(raw_author))
        if entry is None:
            continue
        matches.append(
            AuthorAllowlistMatch(
                item=item,
                entry=entry,
                reason=f"作者关注名单: {entry['username']}#{int(entry['user_id'])}",
            )
        )
    return tuple(matches)


def display_rule_name(rule_name: str, entry: Mapping | None = None) -> str:
    if entry is not None and rule_name.startswith("__author_allowlist__:"):
        return f"关注作者: {entry['username']}"
    if rule_name.startswith("__author_allowlist__:"):
        return "关注作者"
    return rule_name


__all__ = [
    "AuthorAllowlistMatch",
    "build_author_allowlist_matches",
    "display_rule_name",
    "system_rule_for_author_entry",
]
```

- [ ] **Step 4: Run tests and commit**

Run: `pytest content_watch/tests/test_author_allowlist.py -q`

Expected: PASS.

Commit:

```bash
git add content_watch/author_allowlist.py content_watch/tests/test_author_allowlist.py
git commit -m "feat(watch): add author allowlist matcher"
```

---

### Task 5: Integrate Fast Lane Into Watch Tick

**Files:**
- Modify: `watch_runtime/ticks.py`
- Test: `watch_runtime/tests/test_ticks.py`

- [ ] **Step 1: Write failing fast-lane runtime test**

Add to `watch_runtime/tests/test_ticks.py`:

```python
def test_author_allowlist_hit_bypasses_llm_and_dispatches_immediately():
    settings = _settings()
    rule = _rule()
    item = WatchItem(
        topic_id=777,
        source_key="latest",
        title="ordinary title",
        url="https://linux.do/t/777",
        author="42",
        created_at=datetime.now(tz=timezone.utc),
        excerpt="",
    )
    store = _Store(rule)
    store.list_author_allowlist_entries = lambda enabled_only=False: [
        {
            "id": 1,
            "username": "Alice",
            "username_normalized": "alice",
            "user_id": 42,
            "enabled": True,
            "note": "",
            "created_at": "2026-06-30T00:00:00+00:00",
            "updated_at": "2026-06-30T00:00:00+00:00",
            "last_verified_at": "2026-06-30T00:00:00+00:00",
        }
    ]
    push_strategy = _PushStrategy()

    class FailingSemanticJudge:
        async def batch_judge(self, items):
            raise AssertionError("allowlist fast lane must not call LLM")

    asyncio.run(
        run_scan_tick(
            runtime=_runtime(item, settings, FailingSemanticJudge(), push_strategy),
            store=store,  # type: ignore[arg-type]
            service_provider=lambda: None,
        )
    )

    assert store.hit_rules[0] == "__author_allowlist__:42"
    assert store.hit_statuses[0] == "pending"
    assert push_strategy.dispatched == [1]
    assert store.runs[-1].hit_count >= 1
```

Update `_Store.record_hit` in the test helper to accept `notified_at=None`:

```python
def record_hit(
    self,
    verdict,
    *,
    item_id: int,
    score: float,
    reasons,
    status: str = "pending",
    notified_at=None,
):
```

- [ ] **Step 2: Run runtime test and verify failure**

Run:

```bash
pytest watch_runtime/tests/test_ticks.py::test_author_allowlist_hit_bypasses_llm_and_dispatches_immediately -q
```

Expected: failure because no allowlist hit is recorded.

- [ ] **Step 3: Implement fast-lane helper in `watch_runtime/ticks.py`**

Add imports inside `run_scan_tick` local import block:

```python
from content_watch.author_allowlist import (
    build_author_allowlist_matches,
    system_rule_for_author_entry,
)
from content_watch.dedup import compute_dedup_key, DedupAction, DedupVerdict
from content_watch.rules import ItemScore
```

Add helper functions near `_score_for_rule`:

```python
def _author_allowlist_score(rule_name: str, reason: str, threshold: float) -> ItemScore:
    from content_watch.rules import Reason

    return ItemScore(
        total_score=threshold,
        matched_rules=(rule_name,),
        reasons=(
            Reason(
                rule_name=rule_name,
                matcher="author_allowlist",
                target_field="author",
                matched_value=reason,
                contribution=threshold,
            ),
        ),
        blocked_by=None,
        signal_score=threshold,
    )


def _process_author_allowlist_fast_lane(
    *,
    store: WatchStore,
    runtime: Mapping[str, Any],
    fetched_items: tuple[WatchItem, ...],
) -> tuple[int, int]:
    from content_watch.dedup import should_dispatch
    from content_watch.explain import reason_lines
    from content_watch.author_allowlist import build_author_allowlist_matches, system_rule_for_author_entry

    try:
        entries = store.list_author_allowlist_entries(enabled_only=True)
    except Exception as exc:  # noqa: BLE001
        logger.warning("watch scan: author allowlist load failed; skipping fast lane (%s)", exc)
        return 0, 0

    hit_count = 0
    notify_count = 0
    threshold = float(runtime["watch_settings"].instant_push_score_threshold)
    for match in build_author_allowlist_matches(fetched_items, entries):
        rule = system_rule_for_author_entry(match.entry)
        matched_item = WatchItem(
            topic_id=match.item.topic_id,
            source_key=match.item.source_key,
            title=match.item.title,
            url=match.item.url,
            author=match.item.author,
            created_at=match.item.created_at,
            excerpt=match.item.excerpt,
            matched_rules=(rule.name,),
            score=threshold,
        )
        score = _author_allowlist_score(rule.name, match.reason, threshold)
        verdicts = runtime["dedup"].evaluate(matched_item, [rule])
        if not verdicts:
            continue
        item_id = store.upsert_item(matched_item)
        reasons = tuple(reason_lines(score)) or (match.reason,)
        for verdict in verdicts:
            if not should_dispatch(verdict):
                runtime["dedup"].register(verdict)
                continue
            hit_id = store.record_hit(
                verdict,
                item_id=item_id,
                score=threshold,
                reasons=reasons,
                status="pending",
            )
            hit_count += 1
            outcome = runtime["push_strategy"].dispatch_one(
                hit_id=hit_id,
                item=matched_item,
                score=threshold,
                reasons=reasons,
                notify_channels=(),
            )
            notify_count += outcome.total_pushed
            runtime["dedup"].register(verdict)
    return hit_count, notify_count
```

- [ ] **Step 4: Call fast lane after fetch**

In `run_scan_tick`, after debug-title logging and before the ordinary `try:` block processing collector/pipeline, initialize:

```python
allowlist_hit_count = 0
allowlist_notify_count = 0
try:
    allowlist_hit_count, allowlist_notify_count = _process_author_allowlist_fast_lane(
        store=store,
        runtime=runtime,
        fetched_items=scan_result.fetched,
    )
except Exception as exc:  # noqa: BLE001
    logger.warning("watch scan: author allowlist fast lane failed; continuing (%s)", exc)
```

Then after normal processing and before `store.record_run(...)`, add:

```python
hit_count += allowlist_hit_count
notify_count += allowlist_notify_count
```

Ensure allowlist errors do not append to the `errors` list.

- [ ] **Step 5: Run runtime tests and commit**

Run:

```bash
pytest watch_runtime/tests/test_ticks.py -q
```

Expected: PASS.

Commit:

```bash
git add watch_runtime/ticks.py watch_runtime/tests/test_ticks.py
git commit -m "feat(watch): dispatch author allowlist fast lane"
```

---

### Task 6: Hit Display Label Cleanup

**Files:**
- Modify: `web_admin/routers/watch.py`
- Test: `web_admin/tests/test_watch_api.py`

- [ ] **Step 1: Add API display test**

Add to the hit-list or hit-detail tests in `web_admin/tests/test_watch_api.py`:

```python
def test_hit_response_displays_author_allowlist_rule_name(client, viewer_token, mock_assembly):
    mock_assembly.store().list_hits.return_value = (
        [
            {
                "id": 1,
                "rule_name": "__author_allowlist__:42",
                "topic_id": 777,
                "source_key": "latest",
                "title": "hello",
                "first_seen_at": "2026-06-30T00:00:00+00:00",
                "last_seen_at": "2026-06-30T00:00:00+00:00",
                "status": "pending",
                "score": 1.0,
                "judge_status": None,
            }
        ],
        1,
    )

    resp = client.get("/watch/hits", headers=_auth(viewer_token))

    assert resp.status_code == 200
    assert resp.json()["items"][0]["rule_name"] == "关注作者"
```

Use `list_recent_hits_with_details.return_value` and `count_hits.return_value`; those are the exact store methods used by `GET /watch/hits`.

- [ ] **Step 2: Run test and verify failure**

Run: `pytest web_admin/tests/test_watch_api.py -q`

Expected: the response shows `__author_allowlist__:42`.

- [ ] **Step 3: Apply display mapping**

In `web_admin/routers/watch.py`, add:

```python
def _display_watch_rule_name(rule_name: str) -> str:
    if str(rule_name or "").startswith("__author_allowlist__:"):
        return "关注作者"
    return rule_name
```

Use `_display_watch_rule_name(...)` when constructing `HitResponse` and hit detail rule labels.

- [ ] **Step 4: Run tests and commit**

Run: `pytest web_admin/tests/test_watch_api.py -q`

Expected: PASS.

Commit:

```bash
git add web_admin/routers/watch.py web_admin/tests/test_watch_api.py
git commit -m "fix(web-admin): label author allowlist hits"
```

---

### Task 7: Frontend Types, Page, Route, Navigation

**Files:**
- Create: `web_admin/frontend/src/types/authorAllowlist.ts`
- Create: `web_admin/frontend/src/pages/AuthorAllowlistPage.tsx`
- Modify: `web_admin/frontend/src/App.tsx`
- Modify: `web_admin/frontend/src/layout/navigation.ts`
- Test: `web_admin/frontend/src/pages/__tests__/AuthorAllowlistPage.test.tsx`

- [ ] **Step 1: Create frontend types**

Create `web_admin/frontend/src/types/authorAllowlist.ts`:

```typescript
export interface AuthorAllowlistEntry {
  id: number;
  username: string;
  username_normalized: string;
  user_id: number;
  enabled: boolean;
  note: string;
  created_at: string;
  updated_at: string;
  last_verified_at: string;
}

export interface AuthorAllowlistResolveBody {
  username?: string;
  user_id?: number;
}

export interface AuthorAllowlistCreateBody extends AuthorAllowlistResolveBody {
  enabled: boolean;
  note: string;
}

export interface AuthorAllowlistUpdateBody {
  username?: string;
  user_id?: number;
  enabled?: boolean;
  note?: string;
}

export interface AuthorAllowlistResolveResponse {
  username: string;
  user_id: number;
  verified_at: string;
}
```

- [ ] **Step 2: Write failing frontend test**

Create `web_admin/frontend/src/pages/__tests__/AuthorAllowlistPage.test.tsx`:

```typescript
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { ToastProvider } from '../../components/Toast';
import { AuthorAllowlistPage } from '../AuthorAllowlistPage';
import { api } from '../../api/client';

vi.mock('../../api/client', async () => {
  const actual = await vi.importActual<typeof import('../../api/client')>('../../api/client');
  return {
    ...actual,
    api: {
      get: vi.fn(),
      post: vi.fn(),
      patch: vi.fn(),
      delete: vi.fn(),
    },
  };
});

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { username: 'operator', role: 'operator' } }),
}));

function renderPage() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <AuthorAllowlistPage />
      </ToastProvider>
    </MemoryRouter>,
  );
}

describe('AuthorAllowlistPage', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(api.get).mockResolvedValue([
      {
        id: 1,
        username: 'Alice',
        username_normalized: 'alice',
        user_id: 42,
        enabled: true,
        note: 'trusted',
        created_at: '2026-06-30T00:00:00+00:00',
        updated_at: '2026-06-30T00:00:00+00:00',
        last_verified_at: '2026-06-30T00:00:00+00:00',
      },
    ]);
  });

  it('renders allowlist rows', async () => {
    renderPage();

    expect(await screen.findByText('Alice')).toBeInTheDocument();
    expect(screen.getByText('42')).toBeInTheDocument();
    expect(screen.getByText('trusted')).toBeInTheDocument();
  });

  it('resolves username before creating an entry', async () => {
    vi.mocked(api.post)
      .mockResolvedValueOnce({ username: 'Alice', user_id: 42, verified_at: '2026-06-30T00:00:00+00:00' })
      .mockResolvedValueOnce({
        id: 2,
        username: 'Alice',
        username_normalized: 'alice',
        user_id: 42,
        enabled: true,
        note: '',
        created_at: '2026-06-30T00:00:00+00:00',
        updated_at: '2026-06-30T00:00:00+00:00',
        last_verified_at: '2026-06-30T00:00:00+00:00',
      });
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole('button', { name: '新增作者' }));
    await user.type(screen.getByLabelText('用户名'), 'alice');
    await user.click(screen.getByRole('button', { name: '校验' }));
    await waitFor(() => expect(screen.getByDisplayValue('42')).toBeInTheDocument());
    await user.click(screen.getByRole('button', { name: '保存' }));

    expect(api.post).toHaveBeenNthCalledWith(1, '/watch/author-allowlist/resolve', { username: 'alice' });
    expect(api.post).toHaveBeenNthCalledWith(2, '/watch/author-allowlist', {
      username: 'Alice',
      user_id: 42,
      enabled: true,
      note: '',
    });
  });
});
```

- [ ] **Step 3: Run frontend test and verify failure**

Run:

```bash
cd web_admin/frontend
npm test -- AuthorAllowlistPage.test.tsx --run
```

Expected: import failure for `AuthorAllowlistPage`.

- [ ] **Step 4: Implement page**

Create `web_admin/frontend/src/pages/AuthorAllowlistPage.tsx`:

```tsx
import { useMemo, useState } from 'react';
import { api, ApiRequestError } from '../api/client';
import { useAuth } from '../auth/AuthProvider';
import { isOperator } from '../auth/roles';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useToast } from '../components/Toast';
import { useFetch } from '../hooks/useFetch';
import type {
  AuthorAllowlistEntry,
  AuthorAllowlistResolveResponse,
} from '../types/authorAllowlist';

interface FormState {
  id: number | null;
  username: string;
  user_id: string;
  enabled: boolean;
  note: string;
}

const emptyForm: FormState = {
  id: null,
  username: '',
  user_id: '',
  enabled: true,
  note: '',
};

function formatTime(value: string): string {
  if (!value) return '--';
  return new Date(value).toLocaleString('zh-CN');
}

export function AuthorAllowlistPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const canEdit = user ? isOperator(user.role) : false;
  const { data, loading, error, refetch } = useFetch<AuthorAllowlistEntry[]>(
    () => api.get<AuthorAllowlistEntry[]>('/watch/author-allowlist'),
  );
  const [search, setSearch] = useState('');
  const [form, setForm] = useState<FormState | null>(null);
  const [saving, setSaving] = useState(false);
  const [resolving, setResolving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<AuthorAllowlistEntry | null>(null);

  const filtered = useMemo(() => {
    const rows = data || [];
    const q = search.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((row) =>
      row.username.toLowerCase().includes(q)
      || String(row.user_id).includes(q)
      || row.note.toLowerCase().includes(q)
    );
  }, [data, search]);

  const resolveForm = async () => {
    if (!form) return;
    const username = form.username.trim();
    const userId = form.user_id.trim() ? Number(form.user_id) : undefined;
    if (!username && !userId) {
      showToast('error', '用户名和用户 ID 至少填写一个');
      return;
    }
    setResolving(true);
    try {
      const resolved = await api.post<AuthorAllowlistResolveResponse>(
        '/watch/author-allowlist/resolve',
        { username: username || undefined, user_id: userId },
      );
      setForm((prev) => prev ? {
        ...prev,
        username: resolved.username,
        user_id: String(resolved.user_id),
      } : prev);
      showToast('success', '用户校验通过');
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '用户校验失败');
      }
    } finally {
      setResolving(false);
    }
  };

  const saveForm = async () => {
    if (!form) return;
    const username = form.username.trim();
    const userId = form.user_id.trim() ? Number(form.user_id) : undefined;
    if (!username && !userId) {
      showToast('error', '用户名和用户 ID 至少填写一个');
      return;
    }
    setSaving(true);
    try {
      const body = {
        username: username || undefined,
        user_id: userId,
        enabled: form.enabled,
        note: form.note.trim(),
      };
      if (form.id === null) {
        await api.post('/watch/author-allowlist', body);
      } else {
        await api.patch(`/watch/author-allowlist/${form.id}`, body);
      }
      showToast('success', '关注作者已保存');
      setForm(null);
      refetch();
    } catch (err) {
      if (err instanceof ApiRequestError) {
        showToast('error', err.message, { detail: err.detail, requestId: err.requestId });
      } else {
        showToast('error', '保存失败');
      }
    } finally {
      setSaving(false);
    }
  };

  const deleteEntry = async () => {
    if (!deleteTarget) return;
    try {
      await api.delete(`/watch/author-allowlist/${deleteTarget.id}`);
      showToast('success', '关注作者已删除');
      setDeleteTarget(null);
      refetch();
    } catch {
      showToast('error', '删除失败');
    }
  };

  return (
    <div className="page">
      <div className="page-header">
        <h1>关注作者</h1>
        {canEdit && (
          <button className="btn btn--primary" onClick={() => setForm(emptyForm)}>
            新增作者
          </button>
        )}
      </div>

      <div className="filter-bar">
        <input
          type="text"
          className="filter-input"
          placeholder="搜索用户名、用户 ID 或备注..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <button className="btn btn--secondary" onClick={refetch}>刷新</button>
      </div>

      {loading ? (
        <div className="card-loading"><div className="loading-spinner" /></div>
      ) : error ? (
        <div className="error-alert">
          <p>{error}</p>
          <button className="btn-retry" onClick={refetch}>重试</button>
        </div>
      ) : filtered.length === 0 ? (
        <p className="empty-state">暂无数据</p>
      ) : (
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>状态</th>
                <th>用户名</th>
                <th>用户 ID</th>
                <th>备注</th>
                <th>最近校验</th>
                <th>更新时间</th>
                {canEdit && <th>操作</th>}
              </tr>
            </thead>
            <tbody>
              {filtered.map((row) => (
                <tr key={row.id}>
                  <td>
                    <span className={`status-badge ${row.enabled ? 'status-badge--running' : 'status-badge--stopped'}`}>
                      {row.enabled ? '启用' : '停用'}
                    </span>
                  </td>
                  <td className="td-bold">{row.username}</td>
                  <td>{row.user_id}</td>
                  <td className="td-muted">{row.note || '--'}</td>
                  <td className="td-nowrap">{formatTime(row.last_verified_at)}</td>
                  <td className="td-nowrap">{formatTime(row.updated_at)}</td>
                  {canEdit && (
                    <td className="td-actions">
                      <button
                        className="btn btn--small btn--secondary"
                        onClick={() => setForm({
                          id: row.id,
                          username: row.username,
                          user_id: String(row.user_id),
                          enabled: row.enabled,
                          note: row.note,
                        })}
                      >
                        编辑
                      </button>
                      <button
                        className="btn btn--small btn--danger"
                        onClick={() => setDeleteTarget(row)}
                      >
                        删除
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {form && (
        <div className="modal-backdrop">
          <div className="modal">
            <h2>{form.id === null ? '新增关注作者' : '编辑关注作者'}</h2>
            <div className="form-group">
              <label className="form-label" htmlFor="allowlist-username">用户名</label>
              <input
                id="allowlist-username"
                className="form-input"
                value={form.username}
                onChange={(e) => setForm({ ...form, username: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="allowlist-user-id">用户 ID</label>
              <input
                id="allowlist-user-id"
                className="form-input"
                value={form.user_id}
                onChange={(e) => setForm({ ...form, user_id: e.target.value })}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="allowlist-note">备注</label>
              <input
                id="allowlist-note"
                className="form-input"
                value={form.note}
                onChange={(e) => setForm({ ...form, note: e.target.value })}
              />
            </div>
            <div className="form-group form-group--inline">
              <label className="form-label" htmlFor="allowlist-enabled">启用</label>
              <input
                id="allowlist-enabled"
                type="checkbox"
                checked={form.enabled}
                onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
              />
            </div>
            <div className="form-actions">
              <button className="btn btn--secondary" onClick={() => setForm(null)}>取消</button>
              <button className="btn btn--secondary" onClick={resolveForm} disabled={resolving}>
                {resolving ? '校验中...' : '校验'}
              </button>
              <button className="btn btn--primary" onClick={saveForm} disabled={saving}>
                {saving ? '保存中...' : '保存'}
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="删除关注作者"
        message={`确定要删除 "${deleteTarget?.username}" 吗？`}
        confirmLabel="删除"
        danger
        onConfirm={deleteEntry}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
```

- [ ] **Step 5: Wire route and navigation**

In `web_admin/frontend/src/App.tsx`, import:

```tsx
import { AuthorAllowlistPage } from './pages/AuthorAllowlistPage';
```

Add route near watch/rules routes:

```tsx
<Route path="/author-allowlist" element={<AuthorAllowlistPage />} />
```

In `web_admin/frontend/src/layout/navigation.ts`, add after `rules`:

```typescript
{
  key: 'author-allowlist',
  label: '关注作者',
  path: '/author-allowlist',
  icon: '👤',
  minRole: 'viewer',
  readOnlyForViewer: true,
},
```

- [ ] **Step 6: Run frontend tests and commit**

Run:

```bash
cd web_admin/frontend
npm test -- AuthorAllowlistPage.test.tsx --run
npm test -- navigation.test.ts --run
```

Expected: PASS.

Commit:

```bash
git add web_admin/frontend/src/types/authorAllowlist.ts web_admin/frontend/src/pages/AuthorAllowlistPage.tsx web_admin/frontend/src/pages/__tests__/AuthorAllowlistPage.test.tsx web_admin/frontend/src/App.tsx web_admin/frontend/src/layout/navigation.ts
git commit -m "feat(frontend): add author allowlist page"
```

---

### Task 8: Full Regression

**Files:**
- No new files expected.
- Verify all modified backend and frontend paths.

- [ ] **Step 1: Run focused backend tests**

Run:

```bash
pytest content_watch/tests/test_user_resolver.py content_watch/tests/test_author_allowlist.py content_watch/tests/test_store.py content_watch/tests/test_store_migration.py watch_runtime/tests/test_ticks.py web_admin/tests/test_watch_api.py -q
```

Expected: PASS.

- [ ] **Step 2: Run focused frontend tests**

Run:

```bash
cd web_admin/frontend
npm test -- AuthorAllowlistPage.test.tsx navigation.test.ts --run
```

Expected: PASS.

- [ ] **Step 3: Run broader watch smoke test**

Run:

```bash
python3 scripts/check_web_monitor.py
```

Expected: exits 0 and reports watch/CDKey/Web monitor checks passing.

- [ ] **Step 4: Inspect final diff**

Run:

```bash
git status --short
git log --oneline -8
```

Expected: working tree clean after the task commits, with commits for storage, resolver, API, fast lane, display label, and frontend.

---

## Self-Review

Spec coverage:

- Verified identity persistence: Task 1 and Task 2.
- API CRUD and RBAC: Task 3.
- Fast lane bypassing filters and LLM: Task 4 and Task 5.
- Existing hit/push/dedup reuse: Task 5.
- User-facing label cleanup: Task 6.
- Web Admin maintenance UI: Task 7.
- Regression coverage: Task 8.

Placeholder scan:

- The plan contains no deferred implementation markers or unspecified test steps.

Type consistency:

- Backend row fields are consistently `username`, `username_normalized`, `user_id`, `enabled`, `note`, `created_at`, `updated_at`, `last_verified_at`.
- Frontend types mirror API response fields.
- Internal system rule names consistently use `__author_allowlist__:{user_id}`.
