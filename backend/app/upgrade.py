from sqlalchemy import inspect, text

from . import models
from .database import Base, engine


def prepare_tables():
    with engine.begin() as db:
        db.execute(text("SELECT pg_advisory_xact_lock(9000)"))
        upgrade_old_tables(db)
        Base.metadata.create_all(db)


def upgrade_old_tables(db):
    tables = inspect(db).get_table_names()
    if "users" not in tables:
        return
    columns = {table: [c["name"] for c in inspect(db).get_columns(table)] for table in tables}
    if "owner_id" in columns.get("groups", []):
        db.execute(text("ALTER TABLE groups RENAME COLUMN owner_id TO created_by"))
        db.execute(text("UPDATE members SET member_role = 'admin' WHERE member_role = 'owner'"))
        db.execute(text("UPDATE members SET member_role = 'member' WHERE member_role = 'guardian'"))
    if "user_id" in columns.get("alerts", []):
        db.execute(text("ALTER TABLE alerts RENAME COLUMN user_id TO sender_id"))
    if "last_seen" not in columns["users"]:
        db.execute(text("ALTER TABLE users ADD COLUMN last_seen TIMESTAMPTZ"))
    if "password_changed_at" not in columns["users"]:
        db.execute(text("ALTER TABLE users ADD COLUMN password_changed_at TIMESTAMPTZ"))
