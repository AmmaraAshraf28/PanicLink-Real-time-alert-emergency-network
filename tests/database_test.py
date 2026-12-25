import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv(ROOT / ".env")
SCHEMA = "paniclink_test"
real_url = os.environ["DATABASE_URL"]
os.environ["DATABASE_URL"] = f"{real_url}{'&' if '?' in real_url else '?'}options=-csearch_path%3D{SCHEMA}"

from app.database import SessionLocal, engine
from app.models import Alert, AlertRecipient, Group, Member, User
from app.routes.admin import expire_old_alerts
from app.routes.alerts import alerts_out
from app.security import encrypt, hash_password
from app.upgrade import prepare_tables

results = []
OLD_TABLES = """
CREATE TABLE users (id SERIAL PRIMARY KEY, name VARCHAR(100), email VARCHAR(255) UNIQUE, password_hash VARCHAR(255),
    phone_encrypted TEXT, created_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE groups (id SERIAL PRIMARY KEY, name VARCHAR(100), owner_id INT NOT NULL REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE members (id SERIAL PRIMARY KEY, group_id INT REFERENCES groups(id) ON DELETE CASCADE,
    user_id INT REFERENCES users(id) ON DELETE CASCADE, member_role VARCHAR(10), joined_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE (group_id, user_id));
CREATE TABLE alerts (id SERIAL PRIMARY KEY, group_id INT REFERENCES groups(id) ON DELETE CASCADE,
    user_id INT NOT NULL REFERENCES users(id), message VARCHAR(255), location_encrypted TEXT, status VARCHAR(10),
    client_ip VARCHAR(45), origin VARCHAR(6), created_at TIMESTAMPTZ DEFAULT now(), location_updated_at TIMESTAMPTZ,
    resolved_by INT REFERENCES users(id), resolved_at TIMESTAMPTZ);
"""


def check(name, good, extra=""):
    results.append(bool(good))
    print(("PASS " if good else "FAIL ") + name + ("" if good else f"   [{extra}]"))


setup = create_engine(real_url)
with setup.begin() as db:
    db.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    db.execute(text(f"CREATE SCHEMA {SCHEMA}"))

try:
    place = encrypt('{"lat": 31.5, "lon": 74.3, "note": "Gulberg"}')
    old = datetime.now(timezone.utc) - timedelta(hours=13)
    recent = datetime.now(timezone.utc) - timedelta(hours=11)
    with engine.begin() as db:
        db.execute(text(OLD_TABLES))
        for name in ("Sara", "Ali"):
            db.execute(text("INSERT INTO users (name, email, password_hash, phone_encrypted) VALUES (:n, :e, :p, :f)"),
                       {"n": name, "e": f"{name}@mail.com", "p": hash_password("Pass12345"), "f": encrypt("0300")})
        db.execute(text("INSERT INTO groups (name, owner_id) VALUES ('Family', 1)"))
        db.execute(text("INSERT INTO members (group_id, user_id, member_role) VALUES (1, 1, 'owner'), (1, 2, 'guardian')"))
        for made in (old, recent):
            db.execute(text("INSERT INTO alerts (group_id, user_id, message, location_encrypted, status, client_ip, origin,"
                            " created_at) VALUES (1, 1, 'I need help', :p, 'active', '127.0.0.1', 'LOCAL', :t)"),
                       {"p": place, "t": made})

    prepare_tables()
    prepare_tables()
    with SessionLocal() as db:
        check("Phase 1 users are kept", db.query(User).count() == 2)
        check("owner_id became created_by", db.get(Group, 1).created_by == 1)
        roles = [m.member_role for m in db.query(Member).order_by(Member.user_id)]
        check("owner became admin, guardian became member", roles == ["admin", "member"], roles)
        shown = alerts_out(db.query(Alert).order_by(Alert.id).all(), db)
        check("Phase 1 alerts can still be read", [a["note"] for a in shown] == ["Gulberg", "Gulberg"], shown)
        check("missing tables were created", db.query(AlertRecipient).count() == 0)
        check("one alert expires", expire_old_alerts(db) == 1)
        status = [a.status for a in db.query(Alert).order_by(Alert.id)]
        check("13 hours old is expired, 11 hours old is still active", status == ["expired", "active"], status)
finally:
    engine.dispose()
    with setup.begin() as db:
        db.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))

print(f"\n{sum(results)} of {len(results)} database checks passed")
sys.exit(0 if all(results) else 1)
