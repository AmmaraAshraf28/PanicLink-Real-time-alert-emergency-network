from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from cryptography.fernet import Fernet

from .config import COOKIE_SECURE, FERNET_KEY, JWT_MINUTES, JWT_SECRET, PROXY_IP, SERVER_IP

fernet = Fernet(FERNET_KEY.encode())


def client_ip(request) -> str:
    sender = request.client.host
    if PROXY_IP and sender == PROXY_IP:
        return request.headers.get("x-real-ip") or sender
    return sender


def classify(ip: str) -> str:
    return "LOCAL" if ip in ("127.0.0.1", "::1", SERVER_IP) else "REMOTE"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


USER_ROLE = "user"


def make_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "role": USER_ROLE, "iat": now,
               "exp": now + timedelta(minutes=JWT_MINUTES)}
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def set_login_cookie(response, user_id: int):
    response.set_cookie("token", make_token(user_id), httponly=True,
                        secure=COOKIE_SECURE, samesite="strict", max_age=JWT_MINUTES * 60)


def renew_login(request, response):
    claims = read_token(request.cookies["token"])
    if claims["exp"] - datetime.now(timezone.utc).timestamp() < JWT_MINUTES * 30:
        set_login_cookie(response, int(claims["sub"]))


def read_token(token: str) -> dict:
    return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])


def encrypt(text: str) -> str:
    return fernet.encrypt(text.encode()).decode()


def decrypt(text: str) -> str:
    return fernet.decrypt(text.encode()).decode()
