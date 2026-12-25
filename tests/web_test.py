import http.cookiejar
import json
import random
import re
import sys
import urllib.error
import urllib.request

if len(sys.argv) < 2:
    sys.exit("Use: python tests/web_test.py http://192.168.81.10")

SITE = sys.argv[1].rstrip("/")
API = SITE + "/api/v1"
ON_VM = "localhost" not in SITE and "127.0.0.1" not in SITE
results = []


class Person:
    def __init__(self):
        jar = urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        self.opener = urllib.request.build_opener(jar, urllib.request.ProxyHandler({}))

    def call(self, method, path, body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(API + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with self.opener.open(req, timeout=15) as res:
                return res.status, json.loads(res.read()), res.headers
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read()), error.headers

    def page(self, path):
        req = urllib.request.Request(SITE + path, headers={"Accept": "text/html"})
        with self.opener.open(req, timeout=15) as res:
            return res.status, res.read().decode()


def check(name, good, extra=""):
    results.append(bool(good))
    print(("PASS " if good else "FAIL ") + name + ("" if good else f"   [{extra}]"))


tag = random.randint(10000, 99999)
sara, ali, guest = Person(), Person(), Person()

code, html = guest.page("/")
check("the site opens and shows the PanicLink page", code == 200 and "<title>PanicLink</title>" in html)
code, html = guest.page("/groups")
check("refreshing a Vue page like /groups works", code == 200 and "<title>PanicLink</title>" in html)
code, html = guest.page("/index.html")
check("no secrets in the page", not re.search("JWT_SECRET|FERNET|INTERNAL_TOKEN", html))

code, body, _ = guest.call("GET", "/health")
health = body["data"]
print("     health:", health)
check("health through the site: database true", code == 200 and health["database"] is True, body)

code, body, _ = guest.call("GET", "/whoami")
who = body["data"]
print("     whoami:", who)
if ON_VM:
    web_ip = SITE.split("//")[1].split(":")[0]
    check("health answers with the VM2 hostname", health["hostname"].endswith("-api"), health)
    check("health answers with the VM2 address", health["ip"].endswith(".20"), health)
    check("the backend sees Nginx on VM1 as the client", who["client_ip"] == web_ip, who)
    check("X-Real-IP carries your laptop", who["x_real_ip"] not in (None, web_ip), who)
    check("X-Forwarded-For carries your laptop", who["x_forwarded_for"] == who["x_real_ip"], who)
    fake = guest.call("GET", "/whoami", headers={"X-Real-IP": "1.2.3.4"})[1]["data"]
    check("a made-up X-Real-IP is replaced by Nginx", fake["real_client_ip"] == who["x_real_ip"], fake)

for person, name in ((sara, "Sara"), (ali, "Ali")):
    email = f"{name.lower()}{tag}@mail.com"
    form = {"name": name, "email": email, "password": "Pass12345", "phone": "03001234567"}
    check(f"register {name}", person.call("POST", "/auth/register", form)[0] == 201)
    code, body, headers = person.call("POST", "/auth/login", {"email": email, "password": "Pass12345"})
    check(f"log in {name}", code == 200, body)
cookie = headers.get("Set-Cookie", "").lower()
check("cookie is HttpOnly and SameSite=strict", "httponly" in cookie and "samesite=strict" in cookie, cookie)
check("/auth/me returns the user and role", sara.call("GET", "/auth/me")[1]["data"]["role"] == "user")
check("/auth/me logged out gives 401", guest.call("GET", "/auth/me")[0] == 401)
check("bad form input gives 400", guest.call("POST", "/auth/register", {"name": "", "email": "x"})[0] == 400)

group = sara.call("POST", "/groups", {"name": "Family"})[1]["data"]["id"]
check("add a member", sara.call("POST", f"/groups/{group}/members", {"email": f"ali{tag}@mail.com"})[0] == 201)
sos = {"group_id": group, "message": "I need help", "note": "Gulberg", "latitude": 31.5204, "longitude": 74.3587}
code, body, _ = sara.call("POST", "/sos", sos)
check("the SOS form saves a record", code == 201, body)
alert = body["data"]["id"]
if ON_VM:
    check("the alert is saved as REMOTE (sent from the laptop, not VM2)", body["data"]["origin"] == "REMOTE", body)
missed = ali.call("GET", "/alerts/pending")[1]["data"]
check("Ali gets the alert he missed", [item["id"] for item in missed] == [alert], missed)
check("the records list shows it decrypted", ali.call("GET", "/alerts")[1]["data"][0]["note"] == "Gulberg")
check("resolve works", ali.call("PATCH", f"/alerts/{alert}/resolve")[0] == 200)

check("admin route logged out gives 401", guest.call("GET", "/admin/alerts")[0] == 401)
check("admin route as a user gives 403", sara.call("GET", "/admin/alerts")[0] == 403)
check("admin route with a guessed token gives 403",
      guest.call("GET", "/admin/alerts", headers={"X-Internal-Token": "guess"})[0] == 403)
check("change password", sara.call("PUT", "/auth/password",
                                   {"old_password": "Pass12345", "new_password": "NewPass123"})[0] == 200)
check("log out", sara.call("POST", "/auth/logout")[0] == 200)
check("after logout /auth/me gives 401", sara.call("GET", "/auth/me")[0] == 401)

print(f"\n{sum(results)} of {len(results)} web checks passed")
sys.exit(0 if all(results) else 1)
