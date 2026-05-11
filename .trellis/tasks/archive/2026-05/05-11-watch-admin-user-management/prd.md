# User Management API

## Goal

Provide admin-only endpoints for managing Web Admin users: list, create, update role, change password, deactivate.

## Requirements

1. **User CRUD endpoints**
   - `GET /admin/users` — list all users (admin-only)
   - `POST /admin/users` — create user (admin-only)
   - `PUT /admin/users/{username}/role` — change role (admin-only)
   - `PUT /admin/users/{username}/password` — reset password (admin-only)
   - `DELETE /admin/users/{username}` — deactivate user (admin-only, cannot deactivate self)
   - `PUT /auth/password` — change own password (any authenticated user)

2. **Password strength**
   - Minimum 8 characters for production mode.
   - Dev mode allows any length.

3. **Response schemas**
   - User list returns: username, role, created_at, is_active (never expose password_hash).

## Acceptance Criteria

- [ ] Admin can list/create/update/deactivate users.
- [ ] Users can change their own password.
- [ ] Cannot deactivate yourself.
- [ ] Password strength enforced in production.
- [ ] Tests cover all endpoints and edge cases.

## Out of Scope

- Account lockout after failed attempts.
- Password reset via email.
- Multi-factor authentication.
