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
