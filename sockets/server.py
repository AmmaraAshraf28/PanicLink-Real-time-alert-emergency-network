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

sys.stdout.reconfigure(errors="replace")
HOST = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0"
PORT = int(os.getenv("HUB_PORT", "9000"))
API = os.getenv("HUB_API", "http://127.0.0.1:8000/api/v1")
TOKEN = os.getenv("INTERNAL_TOKEN", "")

clients = {}
lock = threading.Lock()


def origin_of(conn, addr):
    client_ip = addr[0]
    server_ip = conn.getsockname()[0]
    return "LOCAL" if client_ip == "127.0.0.1" or client_ip == server_ip else "REMOTE"


def api(method, path, body=None):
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
        return
    conn.sendall(b"OK authenticated\n")
    with lock:
        old = clients.get(user_id)
        clients[user_id] = conn
    if old is not None:
        try:
            old.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        old.close()
    print(f"[+] user {user_id} authenticated from {addr[0]}:{addr[1]} ({origin}); online: {sorted(clients)}")
    try:
        missed = api("GET", f"/internal/pending/{user_id}")
        for alert in missed:
            conn.sendall((alert["line"] + "\n").encode())
        if missed:
            api("POST", "/internal/delivered", {"user_id": user_id, "alert_ids": [a["id"] for a in missed]})
            print(f"    sent {len(missed)} missed alert(s) to user {user_id}")
        while reader.readline():
            pass
    finally:
        with lock:
            if clients.get(user_id) is conn:
                del clients[user_id]
        print(f"[-] user {user_id} left; online: {sorted(clients)}")


def from_backend(addr, token):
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
    data = json.loads(payload)
    delivered = []
    with lock:
        for uid in data["recipients"]:
            target = clients.get(uid)
            if target is None:
                continue
            try:
                target.sendall((data["line"] + "\n").encode())
                delivered.append(uid)
            except OSError:
                clients.pop(uid, None)
    print(f"[!] {data['line'].split('|')[0]} {data['line']!r} -> delivered to users {delivered}")
    conn.sendall((json.dumps({"delivered": delivered}) + "\n").encode())


def keep_alive(conn):
    conn.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for name, value in (("TCP_KEEPIDLE", 5), ("TCP_KEEPINTVL", 3), ("TCP_KEEPCNT", 3)):
        if hasattr(socket, name):
            conn.setsockopt(socket.IPPROTO_TCP, getattr(socket, name), value)


def handle(conn, addr):
    keep_alive(conn)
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
        else:
            conn.sendall((origin + "\n").encode())
            print(f"    message: {first[:80]!r} -> replied {origin}")
            reader.readline()
            print(f"[-] {addr[0]}:{addr[1]} disconnected")
    except Exception as e:
        print("    error:", e)
    finally:
        conn.close()


def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((HOST, PORT))
    srv.listen()
    print(f"hub listening on {HOST}:{PORT}  (Ctrl+C to stop)")
    try:
        while True:
            conn, addr = srv.accept()
            threading.Thread(target=handle, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        srv.close()


if __name__ == "__main__":
    main()
