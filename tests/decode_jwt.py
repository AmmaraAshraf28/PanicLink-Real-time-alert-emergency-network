"""Shows that a JWT is SIGNED, not encrypted: anyone can read the header and claims.
Usage:  python tests/decode_jwt.py <token value from the cookie>"""
import sys
from datetime import datetime, timezone

import jwt

t = sys.argv[1]
print("header:", jwt.get_unverified_header(t))
claims = jwt.decode(t, options={"verify_signature": False})
print("claims:", claims)
print("expires at (UTC):", datetime.fromtimestamp(claims["exp"], timezone.utc))
