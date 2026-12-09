"""PanicLink socket hub (TCP, port 9000). Python standard library only (+ optional python-dotenv).

Usage:
    python server.py              # binds 0.0.0.0  (tests 3 and 4, and the real hub)
    python server.py 127.0.0.1    # binds loopback only (tests 1 and 2)

The FIRST line a client sends decides what happens:
    AUTH <token>                     a guardian who stays connected; we reply "OK authenticated",
                                     or close the connection if the token is wrong
    PUSH <service-token> <json>      the backend asking us to deliver a line (from 127.0.0.1 only)
    ONLINE <service-token>           the backend asking which users are connected (members list dots)
    anything else                    a plain test client: we reply LOCAL or REMOTE

Lines we push to guardians:
    ALERT|<sender>|<location>|<HH:MM>|<alert id>|<group>
    LOCATION|<alert id>|<lat>,<lon>|<HH:MM>
    RESOLVED|<alert id>|<resolved by>
"""
import json
import os
import secrets
import socket
import sys
import threading
import urllib.request

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))
except ImportError:
    pass

HOST = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0"
PORT = int(os.getenv("HUB_PORT", "9000"))          # 9000 unless .env says otherwise
API = os.getenv("HUB_API", "http://127.0.0.1:8000/api/v1")
TOKEN = os.getenv("INTERNAL_TOKEN", "")

clients = {}                     # user_id -> connected socket of that member
lock = threading.Lock()          # protects `clients` so joins/leaves never break a broadcast


def origin_of(conn, addr):
    """LOCAL if the client is 127.0.0.1 or the server's own IP (the IP it connected to), else REMOTE."""
    client_ip = addr[0]
    server_ip = conn.getsockname()[0]
    return "LOCAL" if client_ip == "127.0.0.1" or client_ip == server_ip else "REMOTE"


def api(method, path, body=None):
    """Call the backend's server-only /internal routes with the service token."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"X-Internal-Token": TOKEN, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as resp:
        return json.loads(resp.read())["data"]


def member_session(conn, reader, token, origin, addr):
    try:
        user_id = api("POST", "/internal/socket-auth", {"token": token})["user_id"]
    except Exception:
        print(f"    {addr[0]}:{addr[1]} rejected: bad token, connection closed")
        return                                                 # handle() closes the connection
    conn.sendall(b"OK authenticated\n")
    with lock:
        old = clients.get(user_id)
        clients[user_id] = conn
    if old is not None:
        try:
            old.shutdown(socket.SHUT_RDWR)                     # same user connected again: keep the newest
        except OSError:                                        # (shutdown really ends it; close() alone does not
            pass                                               #  while its reader thread still holds the socket)
        old.close()
    print(f"[+] user {user_id} authenticated from {addr[0]}:{addr[1]} ({origin}); online: {sorted(clients)}")
    try:
        missed = api("GET", f"/internal/pending/{user_id}")
        for alert in missed:                                   # alerts that arrived while offline
            conn.sendall((alert["line"] + "\n").encode())
        if missed:
            api("POST", "/internal/delivered", {"user_id": user_id, "alert_ids": [a["id"] for a in missed]})
            print(f"    sent {len(missed)} missed alert(s) to user {user_id}")
        while reader.readline():                               # stay connected until the client leaves
            pass
    finally:
        with lock:
            if clients.get(user_id) is conn:
                del clients[user_id]
        print(f"[-] user {user_id} left; online: {sorted(clients)}")


def from_backend(addr, token):
    """Only the backend may PUSH or ask ONLINE: it runs on this PC and knows the service token."""
    return addr[0] == "127.0.0.1" and bool(TOKEN) and secrets.compare_digest(token.encode(), TOKEN.encode())


def online(conn, addr, token):
    if not from_backend(addr, token.strip()):
        conn.sendall(b'{"online": []}\n')
        print(f"    ONLINE refused from {addr[0]}")
        return
    with lock:
        ids = sorted(clients)
    conn.sendall((json.dumps({"online": ids}) + "\n").encode())


def push(conn, addr, rest):
    try:
        token, payload = rest.split(" ", 1)
    except ValueError:
        token, payload = "", "{}"
    if not from_backend(addr, token):
        conn.sendall(b'{"delivered": []}\n')
        print(f"    PUSH refused from {addr[0]}")
        return
    data = json.loads(payload)                                 # {"line": "ALERT|...", "recipients": [2, 3]}
    delivered = []
    with lock:
        for uid in data["recipients"]:
            target = clients.get(uid)
            if target is None:
                continue                                       # offline: stays pending in the database
            try:
                target.sendall((data["line"] + "\n").encode())
                delivered.append(uid)
            except OSError:
                clients.pop(uid, None)                         # dead socket: remove it
    print(f"[!] {data['line'].split('|')[0]} {data['line']!r} -> delivered to users {delivered}")
    conn.sendall((json.dumps({"delivered": delivered}) + "\n").encode())


def handle(conn, addr):
    origin = origin_of(conn, addr)
    print(f"[+] connection from {addr[0]}:{addr[1]} -> {origin}")
    reader = conn.makefile("r", encoding="utf-8")
    try:
        first = reader.readline().strip()
        if first == "AUTH" or first.startswith("AUTH "):
            member_session(conn, reader, first[5:].strip(), origin, addr)
        elif first.startswith("PUSH "):
            push(conn, addr, first[5:])
        elif first == "ONLINE" or first.startswith("ONLINE "):
            online(conn, addr, first[6:])
        else:                                                  # plain test client (the four tests)
            conn.sendall((origin + "\n").encode())
            print(f"    message: {first[:80]!r} -> replied {origin}")
            reader.readline()                                  # wait until the client disconnects
            print(f"[-] {addr[0]}:{addr[1]} disconnected")
    except Exception as e:
        print("    error:", e)
    finally:
        conn.close()


def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)    # the LISTENING socket
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen()
    print(f"hub listening on {HOST}:{PORT}  (Ctrl+C to stop)")
    try:
        while True:
            conn, addr = srv.accept()                          # returns a NEW connected socket per client
            threading.Thread(target=handle, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        srv.close()


if __name__ == "__main__":
    main()
