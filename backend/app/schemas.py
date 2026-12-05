"""One JSON response format + Pydantic models that validate every request body."""
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


def ok(data=None):
    return {"success": True, "data": data, "error": None}


def _bcrypt_limit(value: str) -> str:
    # bcrypt only reads the first 72 BYTES; reject longer passwords instead of silently cutting them
    if len(value.encode()) > 72:
        raise ValueError("password too long (max 72 bytes)")
    return value


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    phone: str = Field(min_length=7, max_length=20, pattern=r"^\+?[0-9 \-]+$")
    _pw = field_validator("password")(_bcrypt_limit)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class PasswordIn(BaseModel):
    old_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)
    _pw = field_validator("new_password")(_bcrypt_limit)


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class AddMemberIn(BaseModel):
    email: EmailStr


class RoleIn(BaseModel):
    role: Literal["admin", "member"]


class SosIn(BaseModel):
    group_id: int
    message: str = Field(min_length=1, max_length=255)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    note: str | None = Field(default=None, max_length=255)


class LocationIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class SocketAuthIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)


class DeliveredIn(BaseModel):
    user_id: int
    alert_ids: list[int]
