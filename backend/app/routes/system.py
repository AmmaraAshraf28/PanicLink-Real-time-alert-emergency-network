import socket

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import SERVER_IP
from ..database import get_db
from ..schemas import ok
from ..security import classify, client_ip

router = APIRouter(tags=["system"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        database = True
    except Exception:
        database = False
    return ok({"hostname": socket.gethostname(), "ip": SERVER_IP, "database": database})


@router.get("/whoami")
def whoami(request: Request):
    sender = request.client.host
    origin = classify(sender)
    return ok({"client_ip": sender, "server_ip": SERVER_IP, "origin": origin, "local": origin == "LOCAL",
               "x_real_ip": request.headers.get("x-real-ip"),
               "x_forwarded_for": request.headers.get("x-forwarded-for"),
               "real_client_ip": client_ip(request)})
