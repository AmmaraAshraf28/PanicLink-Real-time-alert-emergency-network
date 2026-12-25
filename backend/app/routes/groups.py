from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user, membership, require_admin
from ..hub_client import hub_online
from ..models import Alert, AlertRecipient, Group, Member, User
from ..schemas import AddMemberIn, GroupIn, RoleIn, ok

router = APIRouter(tags=["groups"])


def seen_lately(user: User) -> bool:
    return user.last_seen is not None and datetime.now(timezone.utc) - user.last_seen < timedelta(seconds=15)


def count_admins(group_id: int, db: Session) -> int:
    return db.query(Member).filter(Member.group_id == group_id, Member.member_role == "admin").count()


def lock_group(group_id: int, db: Session):
    db.query(Group).filter(Group.id == group_id).with_for_update().first()
    db.expire_all()


@router.post("/groups", status_code=201)
def create_group(body: GroupIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    group = Group(name=body.name, created_by=user.id)
    db.add(group)
    db.flush()
    db.add(Member(group_id=group.id, user_id=user.id, member_role="admin"))
    db.commit()
    return ok({"id": group.id, "name": group.name, "role": "admin"})


@router.get("/groups")
def my_groups(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = (db.query(Group, Member).join(Member, Member.group_id == Group.id)
            .filter(Member.user_id == user.id).order_by(Group.id).all())
    return ok([{"id": g.id, "name": g.name, "created_by": g.created_by, "role": m.member_role} for g, m in rows])


@router.patch("/groups/{group_id}")
def rename_group(group_id: int, body: GroupIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_admin(group_id, user, db)
    group = db.get(Group, group_id)
    group.name = body.name
    db.commit()
    return ok({"id": group.id, "name": group.name})


@router.get("/groups/{group_id}/members")
def list_members(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    membership(group_id, user, db)
    online = hub_online()
    rows = (db.query(Member, User).join(User, User.id == Member.user_id)
            .filter(Member.group_id == group_id).order_by(Member.joined_at, Member.id).all())
    return ok([{"user_id": u.id, "name": u.name, "email": u.email, "role": m.member_role,
                "online": u.id in online or seen_lately(u), "joined_at": m.joined_at.isoformat()} for m, u in rows])


@router.post("/groups/{group_id}/members", status_code=201)
def add_member(group_id: int, body: AddMemberIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_admin(group_id, user, db)
    target = db.query(User).filter(User.email == body.email.lower()).first()
    if target is None:
        raise HTTPException(404, "No user with that email")
    if db.query(Member).filter(Member.group_id == group_id, Member.user_id == target.id).first():
        raise HTTPException(400, "Already in this group")
    db.add(Member(group_id=group_id, user_id=target.id, member_role="member"))
    db.commit()
    return ok({"user_id": target.id, "name": target.name, "role": "member"})


@router.delete("/groups/{group_id}/members/{user_id}")
def remove_member(group_id: int, user_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    membership(group_id, user, db)
    lock_group(group_id, db)
    me = membership(group_id, user, db)
    if user_id != user.id and me.member_role != "admin":
        raise HTTPException(403, "Group admin only")
    target = db.query(Member).filter(Member.group_id == group_id, Member.user_id == user_id).first()
    if target is None:
        raise HTTPException(404, "Member not found")
    new_admin = None
    if target.member_role == "admin" and count_admins(group_id, db) == 1:
        next_member = (db.query(Member).filter(Member.group_id == group_id, Member.user_id != user_id)
                       .order_by(Member.joined_at, Member.id).first())
        if next_member is None:
            raise HTTPException(400, "The only member cannot leave the group")
        next_member.member_role = "admin"
        new_admin = next_member.user_id
    group_alerts = db.query(Alert.id).filter(Alert.group_id == group_id)
    (db.query(AlertRecipient).filter(AlertRecipient.user_id == user_id, AlertRecipient.alert_id.in_(group_alerts))
     .delete(synchronize_session=False))
    db.delete(target)
    db.commit()
    return ok({"removed": user_id, "new_admin": new_admin})


@router.patch("/groups/{group_id}/members/{user_id}/role")
def change_role(group_id: int, user_id: int, body: RoleIn, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    require_admin(group_id, user, db)
    lock_group(group_id, db)
    require_admin(group_id, user, db)
    target = db.query(Member).filter(Member.group_id == group_id, Member.user_id == user_id).first()
    if target is None:
        raise HTTPException(404, "Member not found")
    if target.member_role == "admin" and body.role == "member" and count_admins(group_id, db) == 1:
        raise HTTPException(400, "A group must keep at least one admin")
    target.member_role = body.role
    db.commit()
    return ok({"user_id": user_id, "role": body.role})


@router.get("/users/{user_id}/groups")
def shared_groups(user_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if db.get(User, user_id) is None:
        raise HTTPException(404, "User not found")
    mine = db.query(Member.group_id).filter(Member.user_id == user.id)
    shared = (db.query(Group).join(Member, Member.group_id == Group.id)
              .filter(Member.user_id == user_id, Member.group_id.in_(mine)).order_by(Group.id).all())
    if not shared:
        raise HTTPException(403, "You share no group with this user")
    return ok([{"id": g.id, "name": g.name} for g in shared])
