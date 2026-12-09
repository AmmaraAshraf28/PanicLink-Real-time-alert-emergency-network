"""One JSON response format + Pydantic models that validate every request body."""
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator, model_validator


def ok(data=None):
    return {"success": True, "data": data, "error": None}


def _bcrypt_limit(value: str) -> str:
    # bcrypt only reads the first 72 BYTES; reject longer passwords instead of silently cutting them
    if len(value.encode()) > 72:
        raise ValueError("password too long (max 72 bytes)")
    return value


# Text fields are trimmed first, so "   " counts as empty. Passwords are never trimmed.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]


class RegisterIn(BaseModel):
    name: Name
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    phone: str = Field(min_length=7, max_length=20, pattern=r"^\+?[0-9 \-]+$")   # emergency phone (Fernet)
    _pw = field_validator("password")(_bcrypt_limit)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class PasswordIn(BaseModel):
    old_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)
    _pw = field_validator("new_password")(_bcrypt_limit)


class GroupIn(BaseModel):
    name: Name


class AddMemberIn(BaseModel):
    email: EmailStr


class SosIn(BaseModel):
    """One tap: only group_id is required. The location note and GPS position are optional."""
    group_id: int
    message: Message = "I need help"
    note: Note | None = None                                 # e.g. "Gulberg, near the market"
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def both_or_neither(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("send latitude and longitude together, or neither")
        if self.note == "":
            self.note = None
        return self


class LocationIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class SocketAuthIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)


class DeliveredIn(BaseModel):
    user_id: int
    alert_ids: list[int]
