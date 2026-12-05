"""Groups, group admins, members and shared groups."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import current_user, membership, require_group_admin
from ..models import Group, Member, User
from ..schemas import AddMemberIn, GroupIn, RoleIn, ok

router = APIRouter(tags=["groups"])


def admin_count(group_id: int, db: Session) -> int:
    return db.query(Member).filter(Member.group_id == group_id, Member.member_role == "admin").count()


@router.post("/groups", status_code=201)
def create_group(body: GroupIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    group = Group(name=body.name, created_by=user.id)
    db.add(group)
    db.flush()                                                  # gives group.id
    db.add(Member(group_id=group.id, user_id=user.id, member_role="admin"))   # creator = first admin
    db.commit()
    return ok({"id": group.id, "name": group.name, "role": "admin"})


@router.get("/groups")
def my_groups(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = (db.query(Group, Member).join(Member, Member.group_id == Group.id)
            .filter(Member.user_id == user.id).order_by(Group.id).all())
    return ok([{"id": g.id, "name": g.name, "role": m.member_role} for g, m in rows])


@router.patch("/groups/{group_id}")
def rename_group(group_id: int, body: GroupIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_group_admin(group_id, user, db)
    group = db.get(Group, group_id)
    group.name = body.name
    db.commit()
    return ok({"id": group.id, "name": group.name})


@router.get("/groups/{group_id}/members")
def list_members(group_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    membership(group_id, user, db)
    rows = (db.query(Member, User).join(User, User.id == Member.user_id)
            .filter(Member.group_id == group_id).order_by(Member.joined_at).all())
    return ok([{"user_id": u.id, "name": u.name, "email": u.email, "role": m.member_role,
                "joined_at": m.joined_at.isoformat()} for m, u in rows])


@router.post("/groups/{group_id}/members", status_code=201)
def add_member(group_id: int, body: AddMemberIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_group_admin(group_id, user, db)                     # 403 for a plain member
    target = db.query(User).filter(User.email == body.email.lower()).first()
    if target is None:
        raise HTTPException(404, "No user with that email")
    if db.query(Member).filter(Member.group_id == group_id, Member.user_id == target.id).first():
        raise HTTPException(400, "Already in this group")
    db.add(Member(group_id=group_id, user_id=target.id, member_role="member"))
    db.commit()
    return ok({"user_id": target.id, "role": "member"})


@router.patch("/groups/{group_id}/members/{user_id}/role")
def change_role(group_id: int, user_id: int, body: RoleIn, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    require_group_admin(group_id, user, db)
    target = db.query(Member).filter(Member.group_id == group_id, Member.user_id == user_id).first()
    if target is None:
        raise HTTPException(404, "Member not found")
    if target.member_role == "admin" and body.role == "member" and admin_count(group_id, db) == 1:
        raise HTTPException(400, "A group needs at least one admin")
    target.member_role = body.role
    db.commit()
    return ok({"user_id": user_id, "role": body.role})


@router.delete("/groups/{group_id}/members/{user_id}")
def remove_member(group_id: int, user_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    me = membership(group_id, user, db)
    if user_id != user.id and me.member_role != "admin":
        raise HTTPException(403, "Group admin only")            # only admins remove other people
    target = db.query(Member).filter(Member.group_id == group_id, Member.user_id == user_id).first()
    if target is None:
        raise HTTPException(404, "Member not found")
    promoted = None
    if target.member_role == "admin" and admin_count(group_id, db) == 1:
        successor = (db.query(Member).filter(Member.group_id == group_id, Member.user_id != user_id)
                     .order_by(Member.joined_at, Member.id).first())
        if successor is None:
            raise HTTPException(400, "The only member cannot leave")
        successor.member_role = "admin"                         # server auto-promotes the longest-standing member
        promoted = successor.user_id
    db.delete(target)
    db.commit()
    return ok({"removed": user_id, "promoted": promoted})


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
