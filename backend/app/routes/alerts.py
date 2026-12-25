import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user, membership
from ..hub_client import hub_push
from ..models import Alert, AlertRecipient, Group, Member, User
from ..schemas import LocationIn, SosIn, ok
from ..security import classify, client_ip, decrypt, encrypt, renew_login

router = APIRouter(tags=["alerts"])


def clean(text: str) -> str:
    return text.replace("|", " ").replace("\n", " ").strip()


def read_location(alert: Alert) -> dict:
    return json.loads(decrypt(alert.location_encrypted))


def location_text(loc: dict) -> str:
    parts = []
    if loc.get("note"):
        parts.append(loc["note"])
    if loc.get("lat") is not None:
        parts.append(f"{loc['lat']},{loc['lon']}")
    return " @ ".join(parts) if parts else "location not shared"


def local_time(moment: datetime) -> str:
    return moment.astimezone().strftime("%H:%M")


def build_alert_line(alert: Alert, db: Session) -> str:
    sender, group = db.get(User, alert.sender_id), db.get(Group, alert.group_id)
    loc = read_location(alert)
    note = clean(loc.get("note") or "")
    if loc.get("lat") is not None:
        place = f"{loc['lat']},{loc['lon']}"
    else:
        place = note or "location not shared"
    line = f"ALERT|{alert.id}|{clean(sender.name)}|{clean(group.name)}|{place}|{local_time(alert.created_at)}"
    return f"{line}|{note}" if note and place != note else line


def recipient_ids(alert_id: int, db: Session) -> list[int]:
    return [r.user_id for r in db.query(AlertRecipient).filter(AlertRecipient.alert_id == alert_id)]


def mark_delivered(alert_id: int, user_ids: list[int], db: Session):
    if user_ids:
        (db.query(AlertRecipient)
         .filter(AlertRecipient.alert_id == alert_id, AlertRecipient.user_id.in_(user_ids),
                 AlertRecipient.delivered_at.is_(None))
         .update({"delivered_at": datetime.now(timezone.utc)}, synchronize_session=False))
        db.commit()


def count_delivered(alerts: list[Alert], db: Session) -> dict:
    ids = [alert.id for alert in alerts]
    rows = (db.query(AlertRecipient.alert_id, func.count(AlertRecipient.delivered_at), func.count())
            .filter(AlertRecipient.alert_id.in_(ids)).group_by(AlertRecipient.alert_id).all())
    return {alert_id: (delivered, total) for alert_id, delivered, total in rows}


def alerts_out(alerts: list[Alert], db: Session, audit: bool = False) -> list[dict]:
    people = {a.sender_id for a in alerts} | {a.resolved_by for a in alerts if a.resolved_by}
    users = {u.id: u for u in db.query(User).filter(User.id.in_(people))}
    groups = {g.id: g for g in db.query(Group).filter(Group.id.in_({a.group_id for a in alerts}))}
    counts = count_delivered(alerts, db)
    return [alert_out(a, users, groups, counts.get(a.id, (0, 0)), audit) for a in alerts]


def alert_out(alert: Alert, users: dict, groups: dict, count: tuple, audit: bool) -> dict:
    loc = read_location(alert)
    sender, group = users[alert.sender_id], groups[alert.group_id]
    resolver = users.get(alert.resolved_by)
    delivered, total = count
    has_gps = loc.get("lat") is not None
    out = {"id": alert.id, "group_id": alert.group_id, "group_name": group.name,
           "sender_id": alert.sender_id, "sender_name": sender.name, "message": alert.message,
           "note": loc.get("note"), "latitude": loc.get("lat"), "longitude": loc.get("lon"),
           "location": location_text(loc),
           "map_link": f"https://www.google.com/maps?q={loc['lat']},{loc['lon']}" if has_gps else None,
           "status": alert.status, "origin": alert.origin,
           "created_at": alert.created_at.isoformat(),
           "location_updated_at": alert.location_updated_at.isoformat() if alert.location_updated_at else None,
           "resolved_by": alert.resolved_by, "resolved_by_name": resolver.name if resolver else None,
           "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
           "delivered": delivered, "total": total}
    if audit:
        out["client_ip"] = alert.client_ip
    return out


def get_alert_for(alert_id: int, user: User, db: Session) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alert not found")
    membership(alert.group_id, user, db)
    return alert


@router.post("/sos", status_code=201)
def sos(body: SosIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    membership(body.group_id, user, db)
    ip = client_ip(request)
    location = json.dumps({"lat": body.latitude, "lon": body.longitude, "note": body.note})
    alert = Alert(group_id=body.group_id, sender_id=user.id, message=body.message,
                  location_encrypted=encrypt(location),
                  client_ip=ip, origin=classify(ip))
    db.add(alert)
    db.flush()
    others = [m.user_id for m in db.query(Member).filter(Member.group_id == body.group_id,
                                                         Member.user_id != user.id)]
    db.add_all([AlertRecipient(alert_id=alert.id, user_id=u) for u in others])
    db.commit()
    db.refresh(alert)
    reached = hub_push(build_alert_line(alert, db), others)
    mark_delivered(alert.id, reached, db)
    return ok({"id": alert.id, "status": alert.status, "origin": alert.origin,
               "delivered": len(reached), "total": len(others)})


@router.get("/alerts")
def list_alerts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    my_groups = db.query(Member.group_id).filter(Member.user_id == user.id)
    alerts = (db.query(Alert).filter(Alert.group_id.in_(my_groups))
              .order_by(Alert.created_at.desc(), Alert.id.desc()).all())
    return ok(alerts_out(alerts, db))


@router.get("/alerts/pending")
def pending(request: Request, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    my_groups = db.query(Member.group_id).filter(Member.user_id == user.id)
    rows = (db.query(Alert, AlertRecipient).join(AlertRecipient, AlertRecipient.alert_id == Alert.id)
            .filter(AlertRecipient.user_id == user.id, AlertRecipient.delivered_at.is_(None),
                    Alert.group_id.in_(my_groups))
            .order_by(Alert.id).all())
    result = alerts_out([alert for alert, _ in rows], db)
    now = datetime.now(timezone.utc)
    for _, recipient in rows:
        recipient.delivered_at = now
    if user.last_seen is None or now - user.last_seen > timedelta(seconds=5):
        user.last_seen = now
    renew_login(request, response)
    db.commit()
    return ok(result)


@router.get("/alerts/{alert_id}")
def read_alert(alert_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    alert = get_alert_for(alert_id, user, db)
    return ok(alerts_out([alert], db)[0])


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
    membership(alert.group_id, user, db)
    if alert.status != "active":
        raise HTTPException(400, f"Alert is already {alert.status}")
    alert.status, alert.resolved_by = "resolved", user.id
    alert.resolved_at = datetime.now(timezone.utc)
    db.commit()
    everyone = [m.user_id for m in db.query(Member).filter(Member.group_id == alert.group_id)]
    hub_push(f"RESOLVED|{alert.id}|{clean(user.name)}", everyone)
    return ok({"id": alert.id, "status": "resolved", "resolved_by": user.id, "resolved_by_name": user.name})
