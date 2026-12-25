# PanicLink: Phase 1 and Phase 2

PanicLink lets a person press **SOS** and alert every member of their group at once, with their location.
Phase 1 is the "engine room": a FastAPI backend, a PostgreSQL 16 database and a Python socket hub.
Phase 2 adds the Vue website (`frontend/`) and runs everything on two VMs (`deploy/`).

- **PHASE2_GUIDE.md**: how the website works, how to run it on your laptop, how to set up VM1 and VM2.
- **PHASE2_EVIDENCE.md**: every screenshot and command the Phase 2 brief asks for, test results, and the five questions.
- This file and EVIDENCE_GUIDE.md cover Phase 1.

```
Partner's laptop ──(Wi-Fi)──►  Your laptop
  client.py / curl              ├─ sockets/server.py   0.0.0.0:9000   (socket hub, LOCAL/REMOTE)
                                ├─ FastAPI (uvicorn)   0.0.0.0:8000   (REST API /api/v1/...)
                                └─ PostgreSQL 16       127.0.0.1:5432 (database, local only → refused from outside)
```

## 1. What every file does

| File | Job, in one line |
|---|---|
| `sockets/server.py` | TCP server on port 9000. Plain client → replies LOCAL/REMOTE (the 4 tests). `AUTH <token>` → guardian stays connected and gets alerts (wrong token → connection closed). `PUSH` / `ONLINE` → the backend delivers an alert / asks who is online. |
| `sockets/client.py` | Test mode (4 tests), `--guardian <email> <password>` (or `<token>`: stay connected, print alerts), `--sos ...` (press SOS from the terminal). |
| `backend/app/config.py` | Reads all secrets and settings from `.env`. |
| `backend/app/database.py` | Connects to PostgreSQL with SQLAlchemy (3-second timeout so `/health` can say false fast). |
| `backend/app/models.py` | The 5 tables of the project document (users, groups with `created_by`, members with `admin`/`member`, alerts, tokens) + `alert_recipients` (who still has to receive an alert). |
| `backend/app/schemas.py` | The one JSON response shape + Pydantic input checks (email, password length, empty message, latitude −90..90, …). |
| `backend/app/security.py` | bcrypt, JWT (HS256, 20 min), Fernet encrypt/decrypt, LOCAL/REMOTE rule. |
| `backend/app/deps.py` | Gatekeepers: logged in? (401) group member / group admin? (403) the server, the only admin? the hub? (service token from 127.0.0.1). |
| `backend/app/hub_client.py` | Backend → hub: "push this line to these user ids" and "who is online?". |
| `backend/app/main.py` | Creates the app and the tables, the **server-admin middleware** for `/admin`, the 400/401/403/404/500 handlers and the 12-hour expiry thread. |
| `backend/app/routes/*.py` | `system` (health, whoami), `auth`, `groups`, `alerts` (SOS), `internal` (hub only), `admin` (the server only). |
| `backend/app/upgrade.py` | Creates missing tables and changes Phase 1 tables to the new layout. |
| `backend/make_tables.py` | Runs `upgrade.py`. The VM2 service runs it before the backend starts. |
| `backend/reset_db.py` | Drops every table and creates them again, empty. Only for starting again from zero. |
| `tests/smoke_test.py` | 151 automatic checks of every feature, one by one and together. Run it after setup. |
| `tests/database_test.py` | Checks that a Phase 1 database is upgraded and that alerts expire after 12 hours. Uses its own schema, so your data is not touched. |
| `tests/web_test.py` | Checks the website address: Nginx or Vite, login, form, records. |
| `tests/socket_tests.py` | Runs the four LOCAL/REMOTE socket tests on one laptop (test 4 simulated) on port 9100. |
| `tests/decode_jwt.py` | Prints a JWT's header and claims (evidence that signed ≠ encrypted). |
| `requests/*.json` | Request bodies for `curl -d @requests/file.json` (avoids quote problems on Windows). |

## 2. One-time setup (both laptops)

### 2.1 Install
Python 3.12, Git, PostgreSQL 16, curl (Windows 10+ has `curl.exe`). Linux: also `netcat` (`nc`).

### 2.2 Create the shared Git repository (so BOTH partners have commits)
1. Partner A: on GitHub create a **private** repo `paniclink` (no README), then *Settings → Collaborators → add Partner B*.
2. Partner A: copy this whole folder (without `.env` and `.venv`) and run:
   ```bash
   git init
   git add .gitignore            # commit .gitignore FIRST so .env can never sneak in
   git commit -m "Add .gitignore"
   git add sockets/ README.md requirements.txt .env.example
   git commit -m "Socket server and client with LOCAL/REMOTE tests"
   git branch -M main
   git remote add origin https://github.com/<you>/paniclink.git
   git push -u origin main
   ```
3. Partner B: `git clone` the repo, add `backend/`, `tests/`, `requests/`, then
   `git add backend tests requests && git commit -m "FastAPI backend, models, auth, groups, alerts" && git push`.
4. From now on: `git pull` before you start, small commits, `git push` when something works.
   Before submitting, `git log --oneline` must show both names, and `git status` must never list `.env`.

### 2.3 Python packages
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2.4 Database (PostgreSQL 16)
Linux: `sudo -u postgres psql` — Windows: open **SQL Shell (psql)** and log in as `postgres`.
```sql
CREATE USER paniclink WITH PASSWORD 'choose-a-strong-password';
CREATE DATABASE paniclink OWNER paniclink;
```
Check it listens on **127.0.0.1 only** (`listen_addresses = 'localhost'` in `postgresql.conf`, the default):
```bash
ss -tlnp | grep 5432          # Linux:   must show 127.0.0.1:5432, NOT 0.0.0.0:5432
netstat -an | findstr 5432    # Windows: must show 127.0.0.1:5432 LISTENING
```

### 2.5 Secrets in `.env` (each laptop makes its own; never commit it)
```bash
cp .env.example .env               # Windows: copy .env.example .env
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # → FERNET_KEY
python -c "import secrets; print(secrets.token_urlsafe(48))"                              # → JWT_SECRET
python -c "import secrets; print(secrets.token_urlsafe(48))"                              # → INTERNAL_TOKEN
```
Put the DB password into `DATABASE_URL`, and your LAN IP (`ip addr` / `ipconfig`) into `SERVER_IP`.
**Do not change `FERNET_KEY` later** — data encrypted with the old key can no longer be read.

**Updating from Phase 1?** Nothing to do. The backend changes the old tables the first time it starts and keeps the data.
To start again with an empty database (this deletes everything):
```bash
cd backend && python reset_db.py --yes && cd ..
```

## 3. Run it (always in this order, three terminals)
```bash
# Terminal 1 — backend (from the backend folder)
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000

# Terminal 2 — socket hub
python sockets/server.py            # 0.0.0.0 ; use  python sockets/server.py 127.0.0.1  for tests 1 & 2

# Terminal 3 — self-checks (inside the venv)
python tests/smoke_test.py          # expect: 151 of 151 checks passed
python tests/socket_tests.py        # expect: 4 of 4 socket checks passed
```
Open <http://127.0.0.1:8000/docs> to try every route by clicking.
If your partner can't reach port 8000 or 9000, open the firewall (Windows, admin terminal):
```
netsh advfirewall firewall add rule name="PanicLink 8000" dir=in action=allow protocol=TCP localport=8000
netsh advfirewall firewall add rule name="PanicLink 9000" dir=in action=allow protocol=TCP localport=9000
```
Ubuntu with UFW: `sudo ufw allow 8000/tcp && sudo ufw allow 9000/tcp`. Campus Wi-Fi often blocks laptop-to-laptop traffic → use a phone hotspot.

## 4. All routes (`/api/v1/...`)
| Method | Route | Who |
|---|---|---|
| GET | `/health`, `/whoami` | anyone |
| POST | `/auth/register`, `/auth/login` | anyone |
| POST | `/auth/logout` | logged in |
| GET | `/auth/me` (current user, role, decrypted phone, groups) | logged in |
| PUT | `/auth/password` | logged in |
| POST | `/auth/socket-token` (token for `AUTH <token>` on the hub, 24 h) | logged in |
| POST / GET | `/groups` (create, list mine) | logged in |
| PATCH | `/groups/{id}` (rename) | group admin |
| GET | `/groups/{id}/members` (with `online` true/false from the hub) | group member |
| POST | `/groups/{id}/members` (add by email, joins as member) | group admin |
| PATCH | `/groups/{id}/members/{user_id}/role` (promote or demote) | group admin |
| DELETE | `/groups/{id}/members/{user_id}` | group admin, or yourself (leave) |
| GET | `/users/{user_id}/groups` (shared groups, 403 if none) | logged in |
| POST | `/sos` (only `group_id` is required; note and GPS optional) | group member |
| GET | `/alerts` (my groups, location decrypted), `/alerts/pending` (missed ones) | logged in |
| GET | `/alerts/{id}` | group member (403 for another group) |
| PUT | `/alerts/{id}/location` | the sender |
| PATCH | `/alerts/{id}/resolve` | group member (a guardian, or the sender to cancel) |
| GET | `/admin/alerts` (all alerts with client IP and origin), `/admin/groups`, `/admin/users`, `/admin/stats` | **the server only** |
| POST | `/admin/expire-alerts` | **the server only** |
| POST/GET/POST | `/internal/socket-auth`, `/internal/pending/{id}`, `/internal/delivered` | the hub only |

**Roles.** There is **no human admin**. Every account that registers is a `user`.
The **server itself is the global admin**: it runs everything automatically (builds the recipient list of each alert,
pushes alerts to online members, holds them for offline members, expires alerts after 12 hours, promotes a member when
the last admin leaves). The `/admin` routes accept only the server's service token (`INTERNAL_TOKEN` from `.env`) in the
`X-Internal-Token` header, sent from 127.0.0.1: logged out gets 401, any logged-in person gets 403, and the token sent
from another PC gets 403. So nobody can log in and read every group's alerts.
Inside a group the creator is the first `admin`. An admin adds, removes and renames, and can promote any `member` to admin
or demote an admin. A group always keeps at least one admin: demoting the last one gives 400, and if the last admin leaves,
the longest-standing member is promoted.

**Calling an admin route as the server** (on the server laptop, `<INTERNAL_TOKEN>` from your `.env`):
```bash
curl -H "X-Internal-Token: <INTERNAL_TOKEN>" http://127.0.0.1:8000/api/v1/admin/stats
```

Every reply has the same shape: `{"success": true|false, "data": ..., "error": null|"message"}`.

Evidence commands, the socket test table and the five answers are in **EVIDENCE_GUIDE.md**.

## 5. Notes to remember for Phase 2 and 3
- **Nginx in Phase 2:** behind Nginx every request reaches the backend from VM1's address, never from 127.0.0.1. So
  `/internal` and `/admin` answer 403 through the website even with the right service token.
- **Logout** deletes the cookie. A JWT copied before logout stays valid until it expires (max 20 min). That is how
  stateless JWTs work and is within the brief (15–30 min expiry).
- **HTTPS in Phase 3:** set `COOKIE_SECURE=true` in `.env`, nothing else changes.
