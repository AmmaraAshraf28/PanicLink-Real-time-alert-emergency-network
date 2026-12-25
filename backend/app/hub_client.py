import json
import socket

from .config import HUB_HOST, HUB_PORT, INTERNAL_TOKEN


def _ask(command: str) -> dict:
    with socket.create_connection((HUB_HOST, HUB_PORT), timeout=2) as s:
        s.sendall(f"{command}\n".encode())
        return json.loads(s.makefile("r").readline())


def hub_push(line: str, recipient_ids: list[int]) -> list[int]:
    if not recipient_ids:
        return []
    try:
        payload = json.dumps({"line": line, "recipients": recipient_ids})
        return _ask(f"PUSH {INTERNAL_TOKEN} {payload}")["delivered"]
    except Exception:
        return []


def hub_online() -> set[int]:
    try:
        return set(_ask(f"ONLINE {INTERNAL_TOKEN}")["online"])
    except Exception:
        return set()
