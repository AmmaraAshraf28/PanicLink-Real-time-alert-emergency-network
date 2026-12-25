import base64
import hashlib
import hmac
import http.cookiejar
import json
import os
import random
import socket
import sys
import time
import urllib.error
import urllib.request

API = os.getenv("API", "http://127.0.0.1:8000/api/v1")
HUB = ("127.0.0.1", 9000)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = dict(l.strip().split("=", 1) for l in open(os.path.join(ROOT, ".env")) if "=" in l and not l.startswith("#"))
results = []


class Client:

    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def call(self, method, path, body=None, headers=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(API + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with self.opener.open(req, timeout=10) as r:
                return r.status, json.loads(r.read()), r.headers
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read()), e.headers

    def token(self):
        return next((c.value for c in self.jar if c.name == "token"), None)


def with_cookie(token):
    return {"Cookie": f"token={token}"}


def check(name, cond, extra=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"   [{extra}]" if extra and not cond else ""))


def section(title):
    print(f"\n== {title}")


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_jwt(claims: dict, secret: str) -> str:
    head = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = b64(json.dumps(claims).encode())
    sig = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{b64(sig)}"


def hub(first_line):
    s = socket.create_connection(HUB, timeout=5)
    s.sendall(f"{first_line}\n".encode())
    return s, s.makefile("r", encoding="utf-8")


def guardian(token):
    return hub(f"AUTH {token}")


tag = random.randint(10000, 99999)
anon = Client()
users = {}
for n in ("Sara", "Ali", "Hina", "Lone", "Boss"):
    users[n] = Client()
email = {n: f"{n.lower()}{tag}@mail.com" for n in users}
sara, ali, hina, lone, boss = (users[n] for n in ("Sara", "Ali", "Hina", "Lone", "Boss"))

section("1. Diagnostics: /health and /whoami (public)")
code, body, _ = anon.call("GET", "/health")
d = body["data"]
check("health 200 with hostname, ip and database true", code == 200 and d["database"] is True
      and d["hostname"] and d["ip"] == ENV.get("SERVER_IP"), body)
code, body, _ = anon.call("GET", "/whoami")
d = body["data"]
check("whoami from 127.0.0.1 -> client_ip, server_ip, LOCAL", code == 200 and d["client_ip"] == "127.0.0.1"
      and d["server_ip"] == ENV.get("SERVER_IP") and d["origin"] == "LOCAL" and d["local"] is True, body)

section("2. One JSON format for every answer")
code, body, _ = anon.call("GET", "/no-such-route")
check("unknown route -> 404 in the same JSON shape", code == 404 and body == {"success": False, "data": None, "error": body["error"]}, body)
code, body, _ = anon.call("DELETE", "/health")
check("wrong method -> 405 in the same JSON shape", code == 405 and body["success"] is False, body)
code, body, _ = anon.call("POST", "/auth/login", raw=b"{not json")
check("broken JSON -> 400 (not 422)", code == 400 and "not valid JSON" in body["error"], body)

section("3. Accounts: register, login, cookie, JWT, me, change password")
for n in users:
    code, body, _ = anon.call("POST", "/auth/register", {"name": n, "email": email[n], "password": "Pass12345", "phone": "03001234567"})
    check(f"register {n} -> 201 with role user", code == 201 and body["data"]["role"] == "user", body)
code, body, _ = anon.call("POST", "/auth/register", {"name": "X", "email": email["Sara"].upper(), "password": "Pass12345", "phone": "03001234567"})
check("same email in capitals -> 400 already registered", code == 400, body)
code, body, _ = anon.call("POST", "/auth/register", {"name": "X", "email": "not-an-email", "password": "short", "phone": "1"})
check("invalid input -> 400 (not 422) naming every bad field", code == 400 and all(f in body["error"] for f in ("email", "password", "phone")), body)
code, body, _ = anon.call("POST", "/auth/register", {"name": "   ", "email": f"x{tag}@mail.com", "password": "Pass12345", "phone": "03001234567"})
check("name of only spaces -> 400", code == 400, body)
code, body, _ = anon.call("POST", "/auth/register", {"name": "X", "email": f"y{tag}@mail.com", "password": "ü" * 40, "phone": "03001234567"})
check("password over 72 bytes (bcrypt limit) -> 400", code == 400, body)
code, body, _ = anon.call("POST", "/auth/register", {"name": "Robert'); DROP TABLE users;--", "email": f"bobby{tag}@mail.com", "password": "Pass12345", "phone": "03001234567"})
check("SQL in a name is stored as plain text (ORM, no string SQL) -> 201", code == 201, body)
check("users table still there after that", Client().call("POST", "/auth/login", {"email": email["Sara"], "password": "Pass12345"})[0] == 200)
code, body, _ = anon.call("POST", "/auth/login", {"email": email["Sara"], "password": "wrong"})
check("wrong password -> 401", code == 401, body)
code, body, _ = anon.call("POST", "/auth/login", {"email": f"ghost{tag}@mail.com", "password": "Pass12345"})
check("unknown email -> 401 with the same message", code == 401 and body["error"] == "Wrong email or password", body)
for n, c in users.items():
    code, body, hdr = c.call("POST", "/auth/login", {"email": email[n], "password": "Pass12345"})
    check(f"login {n} -> 200", code == 200 and body["data"]["role"] == "user", body)
cookie = hdr.get("Set-Cookie", "").lower()
check("cookie: HttpOnly, SameSite=strict, Path=/", "httponly" in cookie and "samesite=strict" in cookie and "path=/" in cookie, cookie)
secure_wanted = ENV.get("COOKIE_SECURE", "false").lower() == "true"
check(f"cookie Secure flag follows COOKIE_SECURE={str(secure_wanted).lower()}", ("secure" in cookie.replace("httponly", "")) == secure_wanted, cookie)
head, claims, _ = sara.token().split(".")
head, claims = json.loads(unb64(head)), json.loads(unb64(claims))
check("JWT header alg HS256", head["alg"] == "HS256", head)
check("JWT holds only sub, role, iat, exp (no phone, no password)", set(claims) == {"sub", "role", "iat", "exp"}, claims)
check("JWT expiry between 15 and 30 minutes", 15 * 60 <= claims["exp"] - claims["iat"] <= 30 * 60, claims)
forged = sara.token()[:-4] + ("AAAA" if not sara.token().endswith("AAAA") else "BBBB")
check("JWT with a changed signature -> 401", anon.call("GET", "/auth/me", headers=with_cookie(forged))[0] == 401)
expired = sign_jwt({"sub": claims["sub"], "role": "user", "iat": 1, "exp": 2}, ENV["JWT_SECRET"])
check("expired JWT -> 401", anon.call("GET", "/auth/me", headers=with_cookie(expired))[0] == 401)
check("/auth/me logged out -> 401", anon.call("GET", "/auth/me")[0] == 401)
code, me, _ = sara.call("GET", "/auth/me")
check("/auth/me -> 200 with role user and the decrypted phone", code == 200 and me["data"]["role"] == "user" and me["data"]["phone"] == "03001234567", me)
uid = {n: c.call("GET", "/auth/me")[1]["data"]["id"] for n, c in users.items()}
code, body, _ = hina.call("PUT", "/auth/password", {"old_password": "nope", "new_password": "NewPass123"})
check("change password, wrong old one -> 400", code == 400, body)
code, body, _ = hina.call("PUT", "/auth/password", {"old_password": "Pass12345", "new_password": "Pass12345"})
check("change password to the same one -> 400", code == 400, body)
code, body, _ = hina.call("PUT", "/auth/password", {"old_password": "Pass12345", "new_password": "short"})
check("new password too short -> 400", code == 400, body)
code, body, _ = anon.call("PUT", "/auth/password", {"old_password": "Pass12345", "new_password": "NewPass123"})
check("change password logged out -> 401", code == 401, body)
code, body, _ = hina.call("PUT", "/auth/password", {"old_password": "Pass12345", "new_password": "NewPass123"})
check("change password -> 200", code == 200, body)
past = int(time.time()) - 60
old_cookie = sign_jwt({"sub": str(uid["Hina"]), "role": "user", "iat": past, "exp": past + 1200}, ENV["JWT_SECRET"])
check("a cookie from before the password change -> 401", anon.call("GET", "/auth/me", headers=with_cookie(old_cookie))[0] == 401)
check("the browser that changed the password stays logged in -> 200", hina.call("GET", "/auth/me")[0] == 200)
check("old password no longer works -> 401", Client().call("POST", "/auth/login", {"email": email["Hina"], "password": "Pass12345"})[0] == 401)
check("new password works -> 200", Client().call("POST", "/auth/login", {"email": email["Hina"], "password": "NewPass123"})[0] == 200)

section("4. Roles: every person is a user, the server is the only admin (middleware)")
SRV = {"X-Internal-Token": ENV["INTERNAL_TOKEN"]}
check("admin route logged out -> 401", anon.call("GET", "/admin/alerts")[0] == 401)
check("admin route as a normal user -> 403", sara.call("GET", "/admin/alerts")[0] == 403)
fake_admin = sign_jwt({"sub": str(uid["Sara"]), "role": "admin", "iat": int(time.time()), "exp": int(time.time()) + 600}, "guessed-secret")
check("JWT edited to say role=admin (wrong signature) -> 401", anon.call("GET", "/admin/alerts", headers=with_cookie(fake_admin))[0] == 401)
stale = sign_jwt({"sub": str(uid["Sara"]), "role": "admin", "iat": int(time.time()), "exp": int(time.time()) + 600}, ENV["JWT_SECRET"])
check("even a validly signed JWT saying role=admin -> 403 (no person can be admin)", anon.call("GET", "/admin/alerts", headers=with_cookie(stale))[0] == 403)
check("register cannot ask for admin (extra field ignored)", anon.call("POST", "/auth/register", {"name": "Sneaky", "email": f"sneaky{tag}@mail.com", "password": "Pass12345", "phone": "03001234567", "role": "admin"})[1]["data"]["role"] == "user")
check("admin route with a wrong service token -> 403", anon.call("GET", "/admin/alerts", headers={"X-Internal-Token": "guess"})[0] == 403)
check("a logged-in user adding a wrong service token -> 403", sara.call("GET", "/admin/alerts", headers={"X-Internal-Token": "guess"})[0] == 403)
for route in ("/admin/alerts", "/admin/groups", "/admin/users", "/admin/stats"):
    check(f"the server (service token from 127.0.0.1) GET {route} -> 200", anon.call("GET", route, headers=SRV)[0] == 200)
all_users = anon.call("GET", "/admin/users", headers=SRV)[1]["data"]
check("server's users list shows decrypted phones", any(u["email"] == email["Sara"] and u["phone"] == "03001234567" for u in all_users))
check("no account carries an admin role", all("role" not in u for u in all_users), all_users[:1])
code, body, _ = boss.call("POST", "/auth/login", {"email": email["Boss"], "password": "Pass12345"})
check("every account, Boss too, logs in with role user", body["data"]["role"] == "user" and boss.call("GET", "/admin/stats")[0] == 403, body)
check("hub-only route as a normal user -> 401 (no service token)", sara.call("POST", "/internal/socket-auth", {"token": "x"})[0] == 401)
check("hub-only route with a wrong service token -> 403", anon.call("POST", "/internal/socket-auth", {"token": "x"}, headers={"X-Internal-Token": "x"})[0] == 403)

section("5. Groups: admins and members")
code, body, _ = sara.call("POST", "/groups", {"name": "Family"})
check("create group -> 201, creator is the first admin", code == 201 and body["data"]["role"] == "admin", body)
gid = body["data"]["id"]
check("create group with an empty name -> 400", sara.call("POST", "/groups", {"name": ""})[0] == 400)
check("a null character in a name -> 400 (not 500)", sara.call("POST", "/groups", {"name": "a\0b"})[0] == 400)
check("create group logged out -> 401", anon.call("POST", "/groups", {"name": "X"})[0] == 401)
check("admin adds Ali -> 201 as member", sara.call("POST", f"/groups/{gid}/members", {"email": email["Ali"]})[1]["data"]["role"] == "member")
code, body, _ = ali.call("POST", f"/groups/{gid}/members", {"email": email["Hina"]})
check("member adds someone -> 403", code == 403, body)
check("logged out adds someone -> 401", anon.call("POST", f"/groups/{gid}/members", {"email": email["Hina"]})[0] == 401)
check("add by email in capitals -> 201", sara.call("POST", f"/groups/{gid}/members", {"email": email["Hina"].upper()})[0] == 201)
check("add the same person twice -> 400", sara.call("POST", f"/groups/{gid}/members", {"email": email["Hina"]})[0] == 400)
check("add an email nobody registered -> 404", sara.call("POST", f"/groups/{gid}/members", {"email": f"nobody{tag}@mail.com"})[0] == 404)
check("add to a group that does not exist -> 404", sara.call("POST", "/groups/999999/members", {"email": email["Hina"]})[0] == 404)
code, body, _ = ali.call("GET", "/groups")
check("GET /groups lists Ali's groups with his role", code == 200 and body["data"] == [{"id": gid, "name": "Family", "created_by": uid["Sara"], "role": "member"}], body)
check("member renames the group -> 403", ali.call("PATCH", f"/groups/{gid}", {"name": "Mine"})[0] == 403)
check("admin renames the group -> 200", sara.call("PATCH", f"/groups/{gid}", {"name": "Family"})[0] == 200)
role = lambda who, name, value: who.call("PATCH", f"/groups/{gid}/members/{uid[name]}/role", {"role": value})
check("member promotes himself -> 403", role(ali, "Ali", "admin")[0] == 403)
check("change a role logged out -> 401", role(anon, "Ali", "admin")[0] == 401)
check("outsider changes a role -> 403", role(lone, "Ali", "admin")[0] == 403)
check("a role that does not exist -> 400", role(sara, "Ali", "boss")[0] == 400)
check("change the role of someone outside the group -> 404", role(sara, "Lone", "admin")[0] == 404)
check("demote the last admin -> 400", role(sara, "Sara", "member")[0] == 400)
check("admin promotes Ali -> 200", role(sara, "Ali", "admin")[1]["data"] == {"user_id": uid["Ali"], "role": "admin"})
check("a group can have two admins", [m["role"] for m in sara.call("GET", f"/groups/{gid}/members")[1]["data"]].count("admin") == 2)
check("Ali can now rename the group", ali.call("PATCH", f"/groups/{gid}", {"name": "Family"})[0] == 200)
check("Ali demotes Sara -> 200", role(ali, "Sara", "member")[0] == 200)
check("Sara is no longer an admin -> 403", sara.call("PATCH", f"/groups/{gid}", {"name": "Mine"})[0] == 403)
check("Ali promotes Sara again -> 200", role(ali, "Sara", "admin")[0] == 200)
check("Sara demotes Ali -> 200", role(sara, "Ali", "member")[0] == 200)
check("/auth/me shows the role in each group", ali.call("GET", "/auth/me")[1]["data"]["groups"] == [{"id": gid, "name": "Family", "role": "member"}])
check("outsider reads the members -> 403", lone.call("GET", f"/groups/{gid}/members")[0] == 403)
check("members of a missing group -> 404", sara.call("GET", "/groups/999999/members")[0] == 404)
check("shared groups -> 200", sara.call("GET", f"/users/{uid['Ali']}/groups")[1]["data"] == [{"id": gid, "name": "Family"}])
check("no shared group -> 403", lone.call("GET", f"/users/{uid['Ali']}/groups")[0] == 403)

section("6. Socket hub: AUTH, online dots, service commands")
bad, bad_r = guardian("wrong-token")
check("hub closes the connection on a wrong token", bad_r.readline() == "")
bad_r.close(); bad.close()
s, r = hub("PUSH wrong-token {\"line\": \"ALERT|fake\", \"recipients\": [1]}")
check("PUSH with a wrong service token is refused", json.loads(r.readline())["delivered"] == [])
s.close()
s, r = hub("ONLINE wrong-token")
check("ONLINE with a wrong service token is refused", json.loads(r.readline())["online"] == [])
s.close()
s, r = hub("hello")
check("a plain test client gets LOCAL", r.readline().strip() == "LOCAL")
s.close()
check("hub token needs login -> 401", anon.call("POST", "/auth/socket-token")[0] == 401)
code, body, _ = ali.call("POST", "/auth/socket-token")
check("Ali gets a hub token -> 201", code == 201 and body["data"]["token"], body)
ali_token = body["data"]["token"]
hina_token = hina.call("POST", "/auth/socket-token")[1]["data"]["token"]
a_sock, a_r = guardian(ali_token)
check("hub accepts Ali: OK authenticated", a_r.readline().strip() == "OK authenticated")
time.sleep(0.3)
members = {m["name"]: m for m in sara.call("GET", f"/groups/{gid}/members")[1]["data"]}
check("members list: roles and online dots (Ali online, Hina and Sara offline)",
      members["Sara"]["role"] == "admin" and members["Ali"]["role"] == "member"
      and members["Ali"]["online"] is True and members["Hina"]["online"] is False and members["Sara"]["online"] is False, members)

section("7. SOS: saved, encrypted, pushed live")
code, body, _ = sara.call("POST", "/sos", {"group_id": gid, "note": "Gulberg, near the market", "latitude": 31.5204, "longitude": 74.3587})
check("SOS -> 201, delivered 1 of 2 (Hina offline), origin LOCAL", code == 201 and body["data"]["delivered"] == 1
      and body["data"]["total"] == 2 and body["data"]["origin"] == "LOCAL" and body["data"]["status"] == "active", body)
aid = body["data"]["id"]
t0 = time.time()
line = a_r.readline().strip()
took = time.time() - t0
check(f"Ali gets ALERT|<id>|Sara|Family|<lat,lon>|<time> in {took:.2f}s (under 1 s)",
      line.startswith(f"ALERT|{aid}|Sara|Family|31.5204,74.3587|") and took < 1, line)
code, body, _ = sara.call("POST", "/sos", {"group_id": gid})
check("one-tap SOS with no note and no GPS -> 201", code == 201, body)
aid_tap = body["data"]["id"]
line = a_r.readline().strip()
check("its ALERT line says 'location not shared'", line.startswith(f"ALERT|{aid_tap}|Sara|Family|location not shared|"), line)
check("empty message -> 400", sara.call("POST", "/sos", {"group_id": gid, "message": "  "})[0] == 400)
check("latitude 95 -> 400", sara.call("POST", "/sos", {"group_id": gid, "latitude": 95, "longitude": 0})[0] == 400)
check("latitude without longitude -> 400", sara.call("POST", "/sos", {"group_id": gid, "latitude": 31.5})[0] == 400)
check("group_id missing -> 400", sara.call("POST", "/sos", {"note": "x"})[0] == 400)
check("SOS to a group you are not in -> 403", lone.call("POST", "/sos", {"group_id": gid})[0] == 403)
check("SOS to a missing group -> 404", sara.call("POST", "/sos", {"group_id": 999999})[0] == 404)
check("SOS logged out -> 401", anon.call("POST", "/sos", {"group_id": gid})[0] == 401)
code, body, _ = sara.call("PUT", f"/alerts/{aid}/location", {"latitude": 31.5210, "longitude": 74.3590})
check("live location update -> 200", code == 200, body)
check("Ali gets the LOCATION line", a_r.readline().startswith(f"LOCATION|{aid}|31.521,74.359|"))
check("only the sender updates the location -> 403", ali.call("PUT", f"/alerts/{aid}/location", {"latitude": 1, "longitude": 1})[0] == 403)

section("8. Reading alerts: own groups only, location decrypted, IP for the server (admin) only")
code, body, _ = ali.call("GET", "/alerts")
a = next(x for x in body["data"] if x["id"] == aid)
check("GET /alerts -> decrypted note and position", a["note"] == "Gulberg, near the market" and a["latitude"] == 31.521 and a["map_link"], a)
check("normal users do not see the client IP", "client_ip" not in a, a)
check("outsider's /alerts does not contain this group's alerts", all(x["group_id"] != gid for x in lone.call("GET", "/alerts")[1]["data"]))
check("GET /alerts/{id} as a member -> 200", ali.call("GET", f"/alerts/{aid}")[0] == 200)
check("GET /alerts/{id} of another group -> 403", lone.call("GET", f"/alerts/{aid}")[0] == 403)
check("GET /alerts/{id} that does not exist -> 404", ali.call("GET", "/alerts/999999")[0] == 404)
check("GET /alerts/{id} logged out -> 401", anon.call("GET", f"/alerts/{aid}")[0] == 401)
adm = next(x for x in anon.call("GET", "/admin/alerts", headers=SRV)[1]["data"] if x["id"] == aid)
check("the server sees every alert with client IP and origin", adm["client_ip"] == "127.0.0.1" and adm["origin"] == "LOCAL", adm)
check("a person outside the group cannot read it, even Boss -> 403", boss.call("GET", f"/alerts/{aid}")[0] == 403)
check("the server's groups list shows creator and members", any(g["id"] == gid and g["created_by"] == uid["Sara"] and len(g["members"]) == 3 for g in anon.call("GET", "/admin/groups", headers=SRV)[1]["data"]))

section("9. Offline guardians get missed alerts later")
h_sock, h_r = guardian(hina_token)
check("Hina connects", h_r.readline().strip() == "OK authenticated")
got = [h_r.readline().strip(), h_r.readline().strip()]
check("Hina receives both missed alerts right after OK", got[0].startswith(f"ALERT|{aid}|") and got[1].startswith(f"ALERT|{aid_tap}|"), got)
time.sleep(0.5)
check("sender now sees delivered 2 of 2", next(x for x in sara.call("GET", "/alerts")[1]["data"] if x["id"] == aid)["delivered"] == 2)
h_r.close(); h_sock.close()
time.sleep(0.3)
aid2 = sara.call("POST", "/sos", {"group_id": gid, "message": "Second", "note": "Home"})[1]["data"]["id"]
a_r.readline()
code, body, _ = hina.call("GET", "/alerts/pending")
check("GET /alerts/pending gives the alert she missed", code == 200 and [x["id"] for x in body["data"]] == [aid2], body)
check("someone using the website shows as online", next(m for m in sara.call("GET", f"/groups/{gid}/members")[1]["data"] if m["name"] == "Hina")["online"] is True)
check("pending is empty the second time", hina.call("GET", "/alerts/pending")[1]["data"] == [])

now = int(time.time())
half = sign_jwt({"sub": str(uid["Ali"]), "role": "user", "iat": now - 700, "exp": now + 500}, ENV["JWT_SECRET"])
renewed = Client().call("GET", "/alerts/pending", headers=with_cookie(half))[2].get("Set-Cookie", "")
check("an open website gets a new 20-minute cookie halfway", "token=" in renewed and "Max-Age=1200" in renewed, renewed)
check("a fresh cookie is not renewed", ali.call("GET", "/alerts/pending")[2].get("Set-Cookie") is None)

section("10. Resolve: status turns green for everyone in the group")
s_sock = None
sara_token = sara.call("POST", "/auth/socket-token")[1]["data"]["token"]
s_sock, s_r = guardian(sara_token)
s_r.readline()
time.sleep(0.3)
code, body, _ = ali.call("PATCH", f"/alerts/{aid}/resolve")
check("guardian resolves -> 200 with resolver", code == 200 and body["data"]["status"] == "resolved" and body["data"]["resolved_by_name"] == "Ali", body)
check("Ali gets RESOLVED|id|Ali", a_r.readline().strip() == f"RESOLVED|{aid}|Ali")
check("Sara (the sender) gets it too", s_r.readline().strip() == f"RESOLVED|{aid}|Ali")
check("GET /alerts shows resolved, resolved_by Ali", next(x for x in sara.call("GET", "/alerts")[1]["data"] if x["id"] == aid)["resolved_by_name"] == "Ali")
check("resolve twice -> 400", ali.call("PATCH", f"/alerts/{aid}/resolve")[0] == 400)
check("location update on a resolved alert -> 400", sara.call("PUT", f"/alerts/{aid}/location", {"latitude": 1, "longitude": 1})[0] == 400)
check("outsider resolves -> 403", lone.call("PATCH", f"/alerts/{aid2}/resolve")[0] == 403)
check("resolve a missing alert -> 404", ali.call("PATCH", "/alerts/999999/resolve")[0] == 404)
check("resolve logged out -> 401", anon.call("PATCH", f"/alerts/{aid2}/resolve")[0] == 401)
s_r.close(); s_sock.close()

section("11. Leaving and removing members")
check("member removes another member -> 403", ali.call("DELETE", f"/groups/{gid}/members/{uid['Hina']}")[0] == 403)
aid3 = sara.call("POST", "/sos", {"group_id": gid, "note": "Park"})[1]["data"]["id"]
a_r.readline()
check("admin removes Hina -> 200", sara.call("DELETE", f"/groups/{gid}/members/{uid['Hina']}")[0] == 200)
check("removed member gets no pending alerts from that group", hina.call("GET", "/alerts/pending")[1]["data"] == [])
check("removed member can no longer read the group's alerts -> 403", hina.call("GET", f"/alerts/{aid3}")[0] == 403)
check("remove someone who is not a member -> 404", sara.call("DELETE", f"/groups/{gid}/members/{uid['Lone']}")[0] == 404)
code, body, _ = sara.call("DELETE", f"/groups/{gid}/members/{uid['Sara']}")
check("last admin leaves -> Ali is promoted", code == 200 and body["data"]["new_admin"] == uid["Ali"], body)
check("Ali is now an admin", ali.call("GET", "/groups")[1]["data"][0]["role"] == "admin")
check("the only member cannot leave -> 400", ali.call("DELETE", f"/groups/{gid}/members/{uid['Ali']}")[0] == 400)
a_r.close(); a_sock.close()

section("12. Tokens and logout")
check("Hina changes her password again -> 200", hina.call("PUT", "/auth/password", {"old_password": "NewPass123", "new_password": "NewPass456"})[0] == 200)
s, r = guardian(hina_token)
check("her old hub token stopped working (revoked on password change)", r.readline() == "")
s.close()
check("logout -> 200", sara.call("POST", "/auth/logout")[0] == 200)
check("after logout /auth/me -> 401", sara.call("GET", "/auth/me")[0] == 401)
check("logout when logged out -> 401", anon.call("POST", "/auth/logout")[0] == 401)

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)
