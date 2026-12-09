"""Groups: one owner per group, the other members are guardians.
The owner adds and removes members; every member can see the members list with online dots."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user, membership, require_owner
from ..hub_client import hub_online
from ..models import Alert, AlertRecipient, Group, Member, User
from ..schemas import AddMemberIn, GroupIn, ok

router = APIRouter(tags=["groups"])


@router.post("/groups", status_code=201)
def create_group(body: GroupIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    group = Group(name=body.name, owner_id=user.id)
    db.add(group)
    db.flush()                                                  # gives group.id
    db.add(Member(group_id=group.id, user_id=user.id, member_role="owner"))   # creator = owner
    db.commit()
    return ok({"id": group.id, "name": group.name, "role": "owner"})


@router.get("/groups")
def my_groups(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = (db.query(Group, Member).join(Member, Member.group_id == Group.id)
            .filter(Member.user_id == user.id).order_by(Group.id).all())
    return ok([{"id": g.id, "name": g.name, "owner_id": g.owner_id, "role": m.member_role} for g, m in rows])


@router.patch("/groups/{group_id}")
def rename_group(group_id: int, body: GroupIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_owner(group_id, user, db)
    group = db.get(Group, group_id)
    group.name = body.name
    db.commit()
    return ok({"id": group.id, "name": group.name})


@router.get("/groups/{group_id}/members")
def list_members(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    membership(group_id, user, db)                              # 404 / 403 for outsiders
    online = hub_online()                                       # who has a live connection to the hub
    rows = (db.query(Member, User).join(User, User.id == Member.user_id)
            .filter(Member.group_id == group_id).order_by(Member.joined_at, Member.id).all())
    return ok([{"user_id": u.id, "name": u.name, "email": u.email, "role": m.member_role,
                "online": u.id in online, "joined_at": m.joined_at.isoformat()} for m, u in rows])


@router.post("/groups/{group_id}/members", status_code=201)
def add_member(group_id: int, body: AddMemberIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_owner(group_id, user, db)                           # 403 for a guardian
    target = db.query(User).filter(User.email == body.email.lower()).first()
    if target is None:
        raise HTTPException(404, "No user with that email")
    if db.query(Member).filter(Member.group_id == group_id, Member.user_id == target.id).first():
        raise HTTPException(400, "Already in this group")
    db.add(Member(group_id=group_id, user_id=target.id, member_role="guardian"))
    db.commit()
    return ok({"user_id": target.id, "name": target.name, "role": "guardian"})


@router.delete("/groups/{group_id}/members/{user_id}")
def remove_member(group_id: int, user_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The owner removes anyone; a guardian may only remove themselves (leave the group)."""
    me = membership(group_id, user, db)
    if user_id != user.id and me.member_role != "owner":
        raise HTTPException(403, "Group owner only")
    target = db.query(Member).filter(Member.group_id == group_id, Member.user_id == user_id).first()
    if target is None:
        raise HTTPException(404, "Member not found")
    new_owner = None
    if target.member_role == "owner":                           # the owner is leaving
        successor = (db.query(Member).filter(Member.group_id == group_id, Member.user_id != user_id)
                     .order_by(Member.joined_at, Member.id).first())
        if successor is None:
            raise HTTPException(400, "The only member cannot leave the group")
        successor.member_role = "owner"                         # ownership passes to the longest-standing guardian
        db.get(Group, group_id).owner_id = successor.user_id
        new_owner = successor.user_id
    # a person who left must not receive this group's alerts any more (pending, location or resolved pushes)
    group_alerts = db.query(Alert.id).filter(Alert.group_id == group_id)
    (db.query(AlertRecipient).filter(AlertRecipient.user_id == user_id, AlertRecipient.alert_id.in_(group_alerts))
     .delete(synchronize_session=False))
    db.delete(target)
    db.commit()
    return ok({"removed": user_id, "new_owner": new_owner})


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
