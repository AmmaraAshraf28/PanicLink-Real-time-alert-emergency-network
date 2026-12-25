import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

DATABASE_URL = os.environ["DATABASE_URL"]
JWT_SECRET = os.environ["JWT_SECRET"]
FERNET_KEY = os.environ["FERNET_KEY"]
INTERNAL_TOKEN = os.environ["INTERNAL_TOKEN"]
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
SERVER_IP = os.getenv("SERVER_IP", "127.0.0.1")
PROXY_IP = os.getenv("PROXY_IP", "")
HUB_HOST = os.getenv("HUB_HOST", "127.0.0.1")
HUB_PORT = int(os.getenv("HUB_PORT", "9000"))
JWT_MINUTES = 20
ALERT_EXPIRY_HOURS = 12
