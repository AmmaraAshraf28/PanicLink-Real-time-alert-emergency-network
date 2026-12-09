"""bcrypt passwords, JWT tokens, Fernet encryption and the LOCAL/REMOTE rule."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from cryptography.fernet import Fernet

from .config import FERNET_KEY, JWT_MINUTES, JWT_SECRET, SERVER_IP

fernet = Fernet(FERNET_KEY.encode())


def classify(client_ip: str) -> str:
    return "LOCAL" if client_ip in ("127.0.0.1", "::1", SERVER_IP) else "REMOTE"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:                       # e.g. more than 72 bytes: treat as a wrong password, not a 500
        return False


USER_ROLE = "user"   # every person's account role; the "admin" role belongs to the server alone (deps.server_check)


def make_token(user_id: int) -> str:
    # only the user id, the role and the times: a JWT is SIGNED, not encrypted, so anyone can read it
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "role": USER_ROLE, "iat": now,
               "exp": now + timedelta(minutes=JWT_MINUTES)}
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def read_token(token: str) -> dict:
    return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])   # checks signature AND expiry


def encrypt(text: str) -> str:
    return fernet.encrypt(text.encode()).decode()


def decrypt(text: str) -> str:
    return fernet.decrypt(text.encode()).decode()
