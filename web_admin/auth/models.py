"""User model and Role enum."""

from __future__ import annotations

from enum import Enum
from dataclasses import dataclass
from datetime import datetime


class Role(str, Enum):
    admin = "admin"
    operator = "operator"
    viewer = "viewer"


@dataclass
class User:
    id: int
    username: str
    password_hash: str
    role: Role
    created_at: str
    is_active: bool = True
