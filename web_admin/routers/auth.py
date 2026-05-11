"""Auth endpoints: login, logout, me."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..auth.dependencies import get_current_user
from ..auth.models import User
from ..auth.service import authenticate
from ..auth.tokens import create_token

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, request: Request):
    config = request.app.state.config
    user = authenticate(config.db_path, body.username, body.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_token(user.username, user.role.value, config.secret_key)
    return LoginResponse(access_token=token)


@router.post("/logout")
def logout():
    """Logout is client-side for JWT — just acknowledge."""
    return {"detail": "Logged out"}


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return UserResponse(id=user.id, username=user.username, role=user.role.value, is_active=user.is_active)


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


@router.put("/password")
def change_password(body: ChangePasswordRequest, request: Request, user: User = Depends(get_current_user)):
    from ..auth.passwords import verify_password
    from ..auth.service import update_password
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Old password is incorrect")
    config = request.app.state.config
    if not config.dev_mode and len(body.new_password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters")
    update_password(config.db_path, user.username, body.new_password)
    return {"detail": "Password updated"}
