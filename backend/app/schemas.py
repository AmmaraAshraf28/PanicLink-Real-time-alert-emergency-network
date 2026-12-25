from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field, StringConstraints, field_validator, model_validator


def ok(data=None):
    return {"success": True, "data": data, "error": None}


def _bcrypt_limit(value: str) -> str:
    if len(value.encode()) > 72:
        raise ValueError("password too long (max 72 bytes)")
    return value


def _no_null(value: str) -> str:
    if "\0" in value:
        raise ValueError("this character is not allowed")
    return value


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), AfterValidator(_no_null)]
Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255), AfterValidator(_no_null)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255), AfterValidator(_no_null)]


class RegisterIn(BaseModel):
    name: Name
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
    name: Name


class RoleIn(BaseModel):
    role: Literal["admin", "member"]


class AddMemberIn(BaseModel):
    email: EmailStr


class SosIn(BaseModel):
    group_id: int
    message: Message = "I need help"
    note: Note | None = None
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
