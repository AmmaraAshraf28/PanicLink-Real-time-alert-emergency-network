"""Admin-only routes. The admin is the SERVER itself, never a person: these routes accept only the
service token (X-Internal-Token from .env) sent from 127.0.0.1.
401 when logged out, 403 for any logged-in user (even a group owner), 403 for a wrong token or the token
from another PC. Checked twice: by the middleware in main.py, and again here by require_server."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..config import ALERT_EXPIRY_HOURS
from ..database import get_db
from ..deps import require_server
from ..models import Alert, AlertRecipient, Group, Member, User
from ..schemas import ok
from ..security import decrypt
from .alerts import alert_out

router = APIRouter(tags=["admin (server only)"], dependencies=[Depends(require_server)])


def expire_old_alerts(db: Session) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=ALERT_EXPIRY_HOURS)
    count = (db.query(Alert).filter(Alert.status == "active", Alert.created_at < cutoff)
             .update({"status": "expired"}, synchronize_session=False))
    db.commit()
    return count


@router.get("/admin/alerts")
def all_alerts(db: Session = Depends(get_db)):
    """Every alert of every group, with the sender's client IP and LOCAL or REMOTE origin (the audit data)."""
    rows = db.query(Alert).order_by(Alert.created_at.desc(), Alert.id.desc()).all()
    return ok([alert_out(a, db, audit=True) for a in rows])


@router.get("/admin/groups")
def all_groups(db: Session = Depends(get_db)):
    out = []
    for g in db.query(Group).order_by(Group.id).all():
        members = (db.query(Member, User).join(User, User.id == Member.user_id)
                   .filter(Member.group_id == g.id).order_by(Member.joined_at, Member.id).all())
        out.append({"id": g.id, "name": g.name, "owner_id": g.owner_id, "created_at": g.created_at.isoformat(),
                    "members": [{"user_id": u.id, "name": u.name, "role": m.member_role} for m, u in members],
                    "alerts": db.query(Alert).filter(Alert.group_id == g.id).count()})
    return ok(out)


@router.get("/admin/users")
def all_users(db: Session = Depends(get_db)):
    return ok([{"id": u.id, "name": u.name, "email": u.email,
                "phone": decrypt(u.phone_encrypted), "created_at": u.created_at.isoformat()}
               for u in db.query(User).order_by(User.id).all()])


@router.get("/admin/stats")
def stats(db: Session = Depends(get_db)):
    return ok({"users": db.query(User).count(), "groups": db.query(Group).count(),
               "alerts": db.query(Alert).count(),
               "active_alerts": db.query(Alert).filter(Alert.status == "active").count(),
               "undelivered": db.query(AlertRecipient).filter(AlertRecipient.delivered_at.is_(None)).count()})


@router.post("/admin/expire-alerts")
def expire_alerts(db: Session = Depends(get_db)):
    return ok({"expired": expire_old_alerts(db)})
