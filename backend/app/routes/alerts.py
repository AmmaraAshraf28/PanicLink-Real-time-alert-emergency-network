"""SOS alerts: create, read, live location, missed alerts, resolve."""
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
    return text.replace("|", " ").replace("\n", " ").strip()   # "|" and newlines separate hub messages


def read_location(alert: Alert) -> dict:
    return json.loads(decrypt(alert.location_encrypted))           # {"lat", "lon", "note"}


def location_text(loc: dict) -> str:
    """What guardians read: the note, the GPS position, or both."""
    parts = []
    if loc.get("note"):
        parts.append(loc["note"])
    if loc.get("lat") is not None:
        parts.append(f"{loc['lat']},{loc['lon']}")
    return " @ ".join(parts) if parts else "location not shared"


def local_time(moment: datetime) -> str:
    return moment.astimezone().strftime("%H:%M")                   # the server's own clock, e.g. 14:32


def build_alert_line(alert: Alert, db: Session) -> str:
    """Hub protocol: ALERT|sender|location|time, followed by the alert id and the group name."""
    sender, group = db.get(User, alert.user_id), db.get(Group, alert.group_id)
    return (f"ALERT|{clean(sender.name)}|{clean(location_text(read_location(alert)))}|"
            f"{local_time(alert.created_at)}|{alert.id}|{clean(group.name)}")


def recipient_ids(alert_id: int, db: Session) -> list[int]:
    return [r.user_id for r in db.query(AlertRecipient).filter(AlertRecipient.alert_id == alert_id)]


def mark_delivered(alert_id: int, user_ids: list[int], db: Session):
    if user_ids:
        (db.query(AlertRecipient)
         .filter(AlertRecipient.alert_id == alert_id, AlertRecipient.user_id.in_(user_ids),
                 AlertRecipient.delivered_at.is_(None))                      # delivered once only
         .update({"delivered_at": datetime.now(timezone.utc)}, synchronize_session=False))
        db.commit()


def alert_out(alert: Alert, db: Session, audit: bool = False) -> dict:
    """The alert as JSON, with the Fernet-encrypted location decrypted.
    audit=True (the server-only /admin routes) adds the sender's client IP."""
    loc = read_location(alert)
    sender, group = db.get(User, alert.user_id), db.get(Group, alert.group_id)
    resolver = db.get(User, alert.resolved_by) if alert.resolved_by else None
    rows = db.query(AlertRecipient).filter(AlertRecipient.alert_id == alert.id).all()
    has_gps = loc.get("lat") is not None
    out = {"id": alert.id, "group_id": alert.group_id, "group_name": group.name,
           "sender_id": alert.user_id, "sender_name": sender.name, "message": alert.message,
           "note": loc.get("note"), "latitude": loc.get("lat"), "longitude": loc.get("lon"),
           "location": location_text(loc),
           "map_link": f"https://www.google.com/maps?q={loc['lat']},{loc['lon']}" if has_gps else None,
           "status": alert.status, "origin": alert.origin,
           "created_at": alert.created_at.isoformat(),
           "location_updated_at": alert.location_updated_at.isoformat() if alert.location_updated_at else None,
           "resolved_by": alert.resolved_by, "resolved_by_name": resolver.name if resolver else None,
           "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
           "delivered": sum(1 for r in rows if r.delivered_at is not None), "total": len(rows)}
    if audit:
        out["client_ip"] = alert.client_ip
    return out


def get_alert_for(alert_id: int, user: User, db: Session) -> Alert:
    """404 if the alert does not exist, 403 if it belongs to a group the user is not in."""
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alert not found")
    membership(alert.group_id, user, db)
    return alert


@router.post("/sos", status_code=201)
def sos(body: SosIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    membership(body.group_id, user, db)                         # 404 / 403 if not in this group
    ip = request.client.host
    location = json.dumps({"lat": body.latitude, "lon": body.longitude, "note": body.note})
    alert = Alert(group_id=body.group_id, user_id=user.id, message=body.message,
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
    return ok({"id": alert.id, "status": alert.status, "origin": alert.origin,
               "delivered": len(reached), "total": len(others)})


@router.get("/alerts")
def list_alerts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    my_groups = db.query(Member.group_id).filter(Member.user_id == user.id)
    alerts = (db.query(Alert).filter(Alert.group_id.in_(my_groups))
              .order_by(Alert.created_at.desc(), Alert.id.desc()).all())
    return ok([alert_out(a, db) for a in alerts])


@router.get("/alerts/pending")
def pending(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Alerts sent while this user was offline. Each one is handed out once."""
    my_groups = db.query(Member.group_id).filter(Member.user_id == user.id)
    rows = (db.query(Alert, AlertRecipient).join(AlertRecipient, AlertRecipient.alert_id == Alert.id)
            .filter(AlertRecipient.user_id == user.id, AlertRecipient.delivered_at.is_(None),
                    Alert.group_id.in_(my_groups))
            .order_by(Alert.id).all())
    result = [alert_out(alert, db) for alert, _ in rows]
    now = datetime.now(timezone.utc)
    for _, recipient in rows:
        recipient.delivered_at = now                            # delivered once, then never again
    db.commit()
    return ok(result)


@router.get("/alerts/{alert_id}")
def read_alert(alert_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    alert = get_alert_for(alert_id, user, db)                   # 403 for another group's alert
    return ok(alert_out(alert, db))


@router.put("/alerts/{alert_id}/location")
def update_location(alert_id: int, body: LocationIn, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alert not found")
    if alert.user_id != user.id:
        raise HTTPException(403, "Only the sender can update the location")
    if alert.status != "active":
        raise HTTPException(400, "Alert is not active")
    note = read_location(alert).get("note")
    now = datetime.now(timezone.utc)
    alert.location_encrypted = encrypt(json.dumps({"lat": body.latitude, "lon": body.longitude, "note": note}))
    alert.location_updated_at = now
    db.commit()
    reached = hub_push(f"LOCATION|{alert.id}|{body.latitude},{body.longitude}|{local_time(now)}",
                       recipient_ids(alert.id, db))
    return ok({"id": alert.id, "pushed_to": len(reached)})


@router.patch("/alerts/{alert_id}/resolve")
def resolve(alert_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alert not found")
    membership(alert.group_id, user, db)                        # 403 for anyone outside the group
    if alert.status != "active":
        raise HTTPException(400, f"Alert is already {alert.status}")
    alert.status, alert.resolved_by = "resolved", user.id
    alert.resolved_at = datetime.now(timezone.utc)
    db.commit()
    everyone = [m.user_id for m in db.query(Member).filter(Member.group_id == alert.group_id)]
    hub_push(f"RESOLVED|{alert.id}|{clean(user.name)}", everyone)   # turns green for the whole group
    return ok({"id": alert.id, "status": "resolved", "resolved_by": user.id, "resolved_by_name": user.name})
