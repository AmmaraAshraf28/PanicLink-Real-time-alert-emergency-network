import sys
from datetime import datetime, timezone

import jwt

t = sys.argv[1]
print("header:", jwt.get_unverified_header(t))
claims = jwt.decode(t, options={"verify_signature": False})
print("claims:", claims)
print("expires at (UTC):", datetime.fromtimestamp(claims["exp"], timezone.utc))
