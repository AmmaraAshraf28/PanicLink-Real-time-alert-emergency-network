"""PanicLink socket client. Three modes:

  Test mode (the four socket tests):
      python client.py <server-ip> [message]

  Guardian mode (stay connected to the hub and print ALERT / LOCATION / RESOLVED lines):
      python client.py <server-ip> --guardian <email> <password>     logs in and gets a hub token itself
      python client.py <server-ip> --guardian <hub-token>            or use a token from POST /auth/socket-token

  SOS mode (log in to the API on port 8000 and press SOS):
      python client.py <server-ip> --sos <email> <password> <group_id> [location note ...] [--gps <lat> <lon>]
      e.g.  python client.py 192.168.1.5 --sos sara@mail.com Pass12345 1 Gulberg near the market
"""
import http.cookiejar
import json
import os
import socket
import sys
import urllib.error
import urllib.request

PORT = int(os.getenv("HUB_PORT", "9000"))


def test_mode(ip, message):
    try:
        with socket.create_connection((ip, PORT), timeout=5) as s:
            me, server = s.getsockname(), s.getpeername()
            print(f"connected: {me[0]}:{me[1]} -> {server[0]}:{server[1]}")
            s.sendall((message + "\n").encode())
            print("reply:", s.recv(1024).decode().strip())
            input("Run  ss -tnp | grep 9000  (or  netstat -an | findstr 9000) now, then press Enter to close... ")
    except OSError as e:
        print("FAILED:", e)


class Api:
    """A tiny HTTP client for the backend that keeps the login cookie, like a browser would."""

    def __init__(self, ip):
        self.base = f"http://{ip}:8000/api/v1"
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with self.opener.open(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def login(self, email, password):
        code, body = self.call("POST", "/auth/login", {"email": email, "password": password})
        print("login:", code, body.get("error") or body["data"])
        return code == 200


def show(line):
    parts = line.split("|")
    if parts[0] == "ALERT" and len(parts) >= 4:
        sender, where, at = parts[1], parts[2], parts[3]
        extra = f" (alert #{parts[4]}, group {parts[5]})" if len(parts) >= 6 else ""
        print(f"\n*** ALERT: {sender} needs help, {where}, {at}{extra}")
        gps = where.split(" @ ")[-1]
        if "," in gps:
            print(f"    map: https://www.google.com/maps?q={gps}")
    elif parts[0] == "LOCATION" and len(parts) == 4:
        print(f">>> alert #{parts[1]} moved to {parts[2]} at {parts[3]}  map: https://www.google.com/maps?q={parts[2]}")
    elif parts[0] == "RESOLVED" and len(parts) >= 2:
        by = f" by {parts[2]}" if len(parts) >= 3 else ""
        print(f"[OK] alert #{parts[1]} resolved{by}")
    else:
        print("<", line)


def guardian_mode(ip, args):
    if len(args) >= 2:                                   # email + password: get a hub token from the API
        api = Api(ip)
        if not api.login(args[0], args[1]):
            return
        code, body = api.call("POST", "/auth/socket-token")
        if code != 201:
            print("could not get a hub token:", body.get("error"))
            return
        token = body["data"]["token"]
    else:
        token = args[0]
    try:
        with socket.create_connection((ip, PORT), timeout=5) as s:
            s.settimeout(None)
            s.sendall(f"AUTH {token}\n".encode())
            lines = s.makefile("r", encoding="utf-8")
            first = lines.readline().strip()
            if first != "OK authenticated":
                print("the hub closed the connection: wrong or expired token")
                return
            print("OK authenticated - waiting for alerts (Ctrl+C to stop)")
            for line in lines:
                show(line.strip())
            print("connection closed by the hub")
    except KeyboardInterrupt:
        print("\nbye")
    except OSError as e:
        print("FAILED:", e)


def sos_mode(ip, args):
    gps = None
    if "--gps" in args:
        i = args.index("--gps")
        gps = (float(args[i + 1]), float(args[i + 2]))
        args = args[:i] + args[i + 3:]
    email, password, group_id, note = args[0], args[1], int(args[2]), " ".join(args[3:])
    api = Api(ip)
    if not api.login(email, password):
        return
    body = {"group_id": group_id}
    if note:
        body["note"] = note
    if gps:
        body["latitude"], body["longitude"] = gps
    code, reply = api.call("POST", "/sos", body)
    print("sos:", code, reply.get("error") or reply["data"])


if __name__ == "__main__":
    argv = sys.argv
    if len(argv) < 2:
        print(__doc__)
    elif len(argv) >= 4 and argv[2] == "--guardian":
        guardian_mode(argv[1], argv[3:])
    elif len(argv) >= 6 and argv[2] == "--sos":
        sos_mode(argv[1], argv[3:])
    elif len(argv) >= 3 and argv[2].startswith("--"):
        print(__doc__)
    else:
        test_mode(argv[1], argv[2] if len(argv) > 2 else "hello")
