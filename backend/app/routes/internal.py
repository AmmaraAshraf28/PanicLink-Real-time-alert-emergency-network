"""Routes only the socket hub may call: the service token from .env, sent from 127.0.0.1."""
import hashlib
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import hub_only
from ..models import Alert, AlertRecipient, Member, Token, User
from ..schemas import DeliveredIn, SocketAuthIn, ok
from .alerts import build_alert_line, clean, mark_delivered

router = APIRouter(tags=["internal (hub only)"], dependencies=[Depends(hub_only)])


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
            .filter(AlertRecipient.user_id == user_id, AlertRecipient.delivered_at.is_(None),
                    Alert.group_id.in_(db.query(Member.group_id).filter(Member.user_id == user_id)))
            .order_by(Alert.id).all())
    out = []
    for a in rows:
        line = build_alert_line(a, db)
        if a.status == "resolved":                             # already handled while this member was offline
            resolver = db.get(User, a.resolved_by)
            line += f"\nRESOLVED|{a.id}|{clean(resolver.name) if resolver else 'someone'}"
        out.append({"id": a.id, "line": line})
    return ok(out)


@router.post("/internal/delivered")
def internal_delivered(body: DeliveredIn, db: Session = Depends(get_db)):
    for alert_id in body.alert_ids:
        mark_delivered(alert_id, [body.user_id], db)
    return ok()
