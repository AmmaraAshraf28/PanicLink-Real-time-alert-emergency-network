"""The template's admin-only routes. The admin is the SERVER, never a person:
401 logged out, 403 for any logged-in user, 200 with the service token from 127.0.0.1."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..config import ALERT_EXPIRY_HOURS
from ..database import get_db
from ..deps import server_admin
from ..models import Alert, AlertRecipient, Group, User
from ..schemas import ok

router = APIRouter(tags=["admin (server only)"], dependencies=[Depends(server_admin)])


def expire_old_alerts(db: Session) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=ALERT_EXPIRY_HOURS)
    count = (db.query(Alert).filter(Alert.status == "active", Alert.created_at < cutoff)
             .update({"status": "expired"}, synchronize_session=False))
    db.commit()
    return count


@router.get("/admin/alerts")
def all_alerts(db: Session = Depends(get_db)):
    rows = db.query(Alert).order_by(Alert.created_at.desc(), Alert.id.desc()).all()
    return ok([{"id": a.id, "group_id": a.group_id, "sender_id": a.sender_id, "status": a.status,
                "client_ip": a.client_ip, "origin": a.origin, "created_at": a.created_at.isoformat()}
               for a in rows])


@router.get("/admin/stats")
def stats(db: Session = Depends(get_db)):
    return ok({"users": db.query(User).count(), "groups": db.query(Group).count(),
               "active_alerts": db.query(Alert).filter(Alert.status == "active").count(),
               "undelivered": db.query(AlertRecipient).filter(AlertRecipient.delivered_at.is_(None)).count()})


@router.post("/admin/expire-alerts")
def expire_alerts(db: Session = Depends(get_db)):
    return ok({"expired": expire_old_alerts(db)})
