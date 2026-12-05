"""How the backend asks the socket hub to push a line to online members."""
import json
import socket

from .config import HUB_HOST, HUB_PORT, INTERNAL_TOKEN


def hub_push(line: str, recipient_ids: list[int]) -> list[int]:
    """Returns the user ids the hub reached. If the hub is down, returns [] and everyone stays pending."""
    if not recipient_ids:
        return []
    try:
        with socket.create_connection((HUB_HOST, HUB_PORT), timeout=2) as s:
            payload = json.dumps({"line": line, "recipients": recipient_ids})
            s.sendall(f"PUSH {INTERNAL_TOKEN} {payload}\n".encode())
            return json.loads(s.makefile("r").readline())["delivered"]
    except Exception:
        return []
