"""Checks that run before route code: who is logged in, which group role, is it the server."""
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
        user_id = int(read_token(token)["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Invalid or expired token")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(401, "Unknown user")
    return user


def membership(group_id: int, user: User, db: Session) -> Member:
    if db.get(Group, group_id) is None:
        raise HTTPException(404, "Group not found")
    m = db.query(Member).filter(Member.group_id == group_id, Member.user_id == user.id).first()
    if m is None:
        raise HTTPException(403, "You are not in this group")
    return m


def require_group_admin(group_id: int, user: User, db: Session) -> Member:
    m = membership(group_id, user, db)
    if m.member_role != "admin":
        raise HTTPException(403, "Group admin only")
    return m


def server_admin(request: Request, x_internal_token: str | None = Header(default=None)) -> str:
    """The server is the global admin: service token + request from 127.0.0.1.
    401 = logged out, 403 = a logged-in person (never the admin) or a token from another PC."""
    if x_internal_token is not None:                       # someone claims to be the server
        local = request.client.host in ("127.0.0.1", "::1")
        if local and secrets.compare_digest(x_internal_token, INTERNAL_TOKEN):
            return "server"
        raise HTTPException(403, "Not the server")
    token = request.cookies.get("token")
    if token:
        try:
            read_token(token)
        except jwt.PyJWTError:
            raise HTTPException(401, "Invalid or expired token")
        raise HTTPException(403, "Admin only")               # logged in, but people are never admin
    raise HTTPException(401, "Not logged in")
