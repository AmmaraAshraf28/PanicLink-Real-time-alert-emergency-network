"""Routes only the socket hub (the server) may call: service token + 127.0.0.1."""
import hashlib
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import server_admin
from ..models import Alert, AlertRecipient, Token
from ..schemas import DeliveredIn, SocketAuthIn, ok
from .alerts import build_alert_line, mark_delivered

router = APIRouter(tags=["internal (server only)"], dependencies=[Depends(server_admin)])


@router.post("/internal/socket-auth")
def socket_auth(body: SocketAuthIn, db: Session = Depends(get_db)):
    digest = hashlib.sha256(body.token.encode()).hexdigest()
    row = db.query(Token).filter(Token.token_hash == digest,
                                 Token.expires_at > datetime.now(timezone.utc)).first()
    if row is None:
        raise HTTPException(401, "Bad or expired token")
    return ok({"user_id": row.user_id})


@router.get("/internal/pending/{user_id}")
def internal_pending(user_id: int, db: Session = Depends(get_db)):
    rows = (db.query(Alert).join(AlertRecipient, AlertRecipient.alert_id == Alert.id)
            .filter(AlertRecipient.user_id == user_id, AlertRecipient.delivered_at.is_(None))
            .order_by(Alert.id).all())
    return ok([{"id": a.id, "line": build_alert_line(a, db)} for a in rows])


@router.post("/internal/delivered")
def internal_delivered(body: DeliveredIn, db: Session = Depends(get_db)):
    for alert_id in body.alert_ids:
        mark_delivered(alert_id, [body.user_id], db)
    return ok()
