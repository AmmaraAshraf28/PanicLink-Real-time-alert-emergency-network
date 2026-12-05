"""SOS alerts: create, live location, list, pending (missed), resolve."""
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user, membership
from ..hub_client import hub_push
from ..models import Alert, AlertRecipient, Group, Member, User
from ..schemas import LocationIn, SosIn, ok
from ..security import classify, decrypt, encrypt

router = APIRouter(tags=["alerts"])


def clean(text: str) -> str:
    return text.replace("|", " ").replace("\n", " ")       # "|" and newlines separate hub messages


def build_alert_line(alert: Alert, db: Session) -> str:
    sender, group = db.get(User, alert.sender_id), db.get(Group, alert.group_id)
    loc = json.loads(decrypt(alert.location_encrypted))
    return (f"ALERT|{alert.id}|{clean(sender.name)}|{clean(group.name)}|"
            f"{loc['lat']},{loc['lon']}|{alert.created_at:%H:%M}")


def recipient_ids(alert_id: int, db: Session) -> list[int]:
    return [r.user_id for r in db.query(AlertRecipient).filter(AlertRecipient.alert_id == alert_id)]


def mark_delivered(alert_id: int, user_ids: list[int], db: Session):
    if user_ids:
        (db.query(AlertRecipient)
         .filter(AlertRecipient.alert_id == alert_id, AlertRecipient.user_id.in_(user_ids),
                 AlertRecipient.delivered_at.is_(None))                      # delivered once only
         .update({"delivered_at": datetime.now(timezone.utc)}, synchronize_session=False))
        db.commit()


def alert_out(alert: Alert, db: Session) -> dict:
    """The alert as JSON, with the Fernet-encrypted location decrypted."""
    loc = json.loads(decrypt(alert.location_encrypted))
    sender, group = db.get(User, alert.sender_id), db.get(Group, alert.group_id)
    rows = db.query(AlertRecipient).filter(AlertRecipient.alert_id == alert.id).all()
    return {"id": alert.id, "group_id": alert.group_id, "group_name": group.name,
            "sender_id": alert.sender_id, "sender_name": sender.name, "message": alert.message,
            "latitude": loc["lat"], "longitude": loc["lon"], "note": loc.get("note"),
            "map_link": f"https://www.google.com/maps?q={loc['lat']},{loc['lon']}",
            "status": alert.status, "origin": alert.origin,   # client IP is only shown on the server-only /admin route
            "created_at": alert.created_at.isoformat(),
            "location_updated_at": alert.location_updated_at.isoformat() if alert.location_updated_at else None,
            "resolved_by": alert.resolved_by,
            "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
            "delivered": sum(1 for r in rows if r.delivered_at is not None), "total": len(rows)}


@router.post("/sos", status_code=201)
def sos(body: SosIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    membership(body.group_id, user, db)                         # 404 / 403 if not in this group
    ip = request.client.host
    location = json.dumps({"lat": body.latitude, "lon": body.longitude, "note": body.note})
    alert = Alert(group_id=body.group_id, sender_id=user.id, message=body.message,
                  location_encrypted=encrypt(location),        # Fernet
                  client_ip=ip, origin=classify(ip))
    db.add(alert)
    db.flush()
    others = [m.user_id for m in db.query(Member).filter(Member.group_id == body.group_id,
                                                         Member.user_id != user.id)]
    db.add_all([AlertRecipient(alert_id=alert.id, user_id=u) for u in others])   # one row per recipient
    db.commit()
    db.refresh(alert)
    reached = hub_push(build_alert_line(alert, db), others)     # online members get it now
    mark_delivered(alert.id, reached, db)
    return ok({"id": alert.id, "origin": alert.origin, "delivered": len(reached), "total": len(others)})


@router.put("/alerts/{alert_id}/location")
def update_location(alert_id: int, body: LocationIn, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alert not found")
    if alert.sender_id != user.id:
        raise HTTPException(403, "Only the sender can update the location")
    if alert.status != "active":
        raise HTTPException(400, "Alert is not active")
    note = json.loads(decrypt(alert.location_encrypted)).get("note")
    now = datetime.now(timezone.utc)
    alert.location_encrypted = encrypt(json.dumps({"lat": body.latitude, "lon": body.longitude, "note": note}))
    alert.location_updated_at = now
    db.commit()
    reached = hub_push(f"LOCATION|{alert.id}|{body.latitude},{body.longitude}|{now:%H:%M}",
                       recipient_ids(alert.id, db))
    return ok({"id": alert.id, "pushed_to": len(reached)})


@router.get("/alerts")
def list_alerts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    my_groups = db.query(Member.group_id).filter(Member.user_id == user.id)
    alerts = (db.query(Alert).filter(Alert.group_id.in_(my_groups))
              .order_by(Alert.created_at.desc(), Alert.id.desc()).all())
    return ok([alert_out(a, db) for a in alerts])


@router.get("/alerts/pending")
def pending(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = (db.query(Alert, AlertRecipient).join(AlertRecipient, AlertRecipient.alert_id == Alert.id)
            .filter(AlertRecipient.user_id == user.id, AlertRecipient.delivered_at.is_(None))
            .order_by(Alert.id).all())
    result = [alert_out(alert, db) for alert, _ in rows]
    now = datetime.now(timezone.utc)
    for _, recipient in rows:
        recipient.delivered_at = now                            # delivered once, then never again
    db.commit()
    return ok(result)


@router.patch("/alerts/{alert_id}/resolve")
def resolve(alert_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alert not found")
    membership(alert.group_id, user, db)                        # 403 for outsiders
    if alert.status != "active":
        raise HTTPException(400, "Alert is already closed")
    alert.status, alert.resolved_by = "resolved", user.id
    alert.resolved_at = datetime.now(timezone.utc)
    db.commit()
    everyone = recipient_ids(alert.id, db) + [alert.sender_id]
    hub_push(f"RESOLVED|{alert.id}", everyone)
    return ok({"id": alert.id, "status": "resolved"})
