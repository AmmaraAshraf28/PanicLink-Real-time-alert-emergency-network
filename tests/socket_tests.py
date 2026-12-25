import os
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 9100
results = []


def check(name, cond, extra=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"   [{extra}]" if extra and not cond else ""))


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def start_server(bind):
    env = dict(os.environ, HUB_PORT=str(PORT), PYTHONUNBUFFERED="1")
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "sockets", "server.py"), bind],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    return p


def stop(p):
    p.terminate()
    out = p.communicate(timeout=5)[0]
    return out


def talk(target, source=None):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(3)
    if source:
        s.bind((source, 0))
    s.connect((target, PORT))
    s.sendall(b"hello\n")
    reply = s.makefile("r").readline().strip()
    me = s.getsockname()[0]
    s.close()
    return me, reply


ip = lan_ip()
print(f"this PC's LAN IP: {ip}\n")

srv = start_server("127.0.0.1")
time.sleep(0.3)
me, reply = talk("127.0.0.1")
check("test 1: bind 127.0.0.1, connect 127.0.0.1 -> LOCAL, client IP 127.0.0.1", reply == "LOCAL" and me == "127.0.0.1", (me, reply))
if ip:
    try:
        talk(ip)
        check("test 2: bind 127.0.0.1, connect to the LAN IP -> refused", False, "it connected")
    except ConnectionRefusedError:
        check("test 2: bind 127.0.0.1, connect to the LAN IP -> refused", True)
log1 = stop(srv)

srv = start_server("0.0.0.0")
time.sleep(0.3)
if ip:
    me, reply = talk(ip)
    check(f"test 3: bind 0.0.0.0, connect to the LAN IP -> LOCAL, client IP {ip}", reply == "LOCAL" and me == ip, (me, reply))
try:
    me, reply = talk("127.0.0.1", source="127.0.0.2")
    check("test 4 (simulated): client from another IP -> REMOTE", reply == "REMOTE" and me == "127.0.0.2", (me, reply))
except OSError as e:
    print("SKIP test 4 simulation (this OS cannot use 127.0.0.2):", e)
log2 = stop(srv)

print("\n--- server output, bound to 127.0.0.1 ---\n" + log1 + "--- server output, bound to 0.0.0.0 ---\n" + log2)
print(f"{sum(results)} of {len(results)} socket checks passed")
sys.exit(0 if all(results) else 1)
