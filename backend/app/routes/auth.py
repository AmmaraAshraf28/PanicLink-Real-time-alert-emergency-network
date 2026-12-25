import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..config import COOKIE_SECURE
from ..database import get_db
from ..deps import current_user
from ..models import Group, Member, Token, User
from ..schemas import LoginIn, PasswordIn, RegisterIn, ok
from ..security import USER_ROLE, check_password, decrypt, encrypt, hash_password, set_login_cookie

router = APIRouter(tags=["auth"])


@router.post("/auth/register", status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(400, "Email already registered")
    user = User(name=body.name, email=email,
                password_hash=hash_password(body.password),
                phone_encrypted=encrypt(body.phone))
    db.add(user)
    db.commit()
    return ok({"id": user.id, "name": user.name, "email": user.email, "role": USER_ROLE})


@router.post("/auth/login")
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if user is None or not check_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    set_login_cookie(response, user.id)
    return ok({"id": user.id, "name": user.name, "role": USER_ROLE})


@router.post("/auth/logout")
def logout(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.last_seen = None
    db.commit()
    response.delete_cookie("token", httponly=True, secure=COOKIE_SECURE, samesite="strict")
    return ok()


@router.get("/auth/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = (db.query(Group, Member).join(Member, Member.group_id == Group.id)
            .filter(Member.user_id == user.id).order_by(Group.id).all())
    return ok({"id": user.id, "name": user.name, "email": user.email, "role": USER_ROLE,
               "phone": decrypt(user.phone_encrypted),
               "groups": [{"id": g.id, "name": g.name, "role": m.member_role} for g, m in rows]})


@router.put("/auth/password")
def change_password(body: PasswordIn, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not check_password(body.old_password, user.password_hash):
        raise HTTPException(400, "Old password is wrong")
    if body.new_password == body.old_password:
        raise HTTPException(400, "New password must be different from the old one")
    user.password_hash = hash_password(body.new_password)
    user.password_changed_at = datetime.now(timezone.utc)
    db.query(Token).filter(Token.user_id == user.id).delete()
    db.commit()
    set_login_cookie(response, user.id)
    return ok()


@router.post("/auth/socket-token", status_code=201)
def socket_token(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.query(Token).filter(Token.user_id == user.id,
                           Token.expires_at <= datetime.now(timezone.utc)).delete()
    raw = secrets.token_urlsafe(32)
    db.add(Token(user_id=user.id, token_hash=hashlib.sha256(raw.encode()).hexdigest(),
                 expires_at=datetime.now(timezone.utc) + timedelta(hours=24)))
    db.commit()
    return ok({"token": raw, "expires_in_hours": 24})
