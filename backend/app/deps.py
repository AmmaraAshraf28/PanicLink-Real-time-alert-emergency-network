import secrets

import jwt
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from .config import INTERNAL_TOKEN
from .database import get_db
from .models import Group, Member, User
from .security import read_token


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get("token")
    if not token:
        raise HTTPException(401, "Not logged in")
    try:
        claims = read_token(token)
        user_id, made_at = int(claims["sub"]), int(claims["iat"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Invalid or expired token")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(401, "Unknown user")
    if user.password_changed_at and made_at < int(user.password_changed_at.timestamp()):
        raise HTTPException(401, "Your password was changed. Log in again.")
    return user


def server_check(request: Request) -> tuple[int, str] | None:
    sent = request.headers.get("x-internal-token")
    if sent is not None:
        local = request.client is not None and request.client.host in ("127.0.0.1", "::1")
        if local and INTERNAL_TOKEN and secrets.compare_digest(sent.encode(), INTERNAL_TOKEN.encode()):
            return None
        return 403, "Not the server"
    token = request.cookies.get("token")
    if token:
        try:
            read_token(token)
        except jwt.PyJWTError:
            return 401, "Invalid or expired token"
        return 403, "Admin only: the server is the admin, not a person"
    return 401, "Not logged in"


def require_server(request: Request) -> str:
    verdict = server_check(request)
    if verdict is not None:
        raise HTTPException(*verdict)
    return "server"


def membership(group_id: int, user: User, db: Session) -> Member:
    if db.get(Group, group_id) is None:
        raise HTTPException(404, "Group not found")
    m = db.query(Member).filter(Member.group_id == group_id, Member.user_id == user.id).first()
    if m is None:
        raise HTTPException(403, "You are not in this group")
    return m


def require_admin(group_id: int, user: User, db: Session) -> Member:
    m = membership(group_id, user, db)
    if m.member_role != "admin":
        raise HTTPException(403, "Group admin only")
    return m


def hub_only(request: Request, x_internal_token: str | None = Header(default=None)) -> str:
    if x_internal_token is None:
        raise HTTPException(401, "Service token missing")
    local = request.client is not None and request.client.host in ("127.0.0.1", "::1")
    if local and INTERNAL_TOKEN and secrets.compare_digest(x_internal_token.encode(), INTERNAL_TOKEN.encode()):
        return "hub"
    raise HTTPException(403, "Not the hub")
