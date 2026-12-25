import sys

from sqlalchemy import MetaData

from app import models
from app.database import Base, engine

if "--yes" not in sys.argv:
    sys.exit("This deletes every PanicLink table and all data. Run: python reset_db.py --yes")
old = MetaData()
old.reflect(engine)
old.drop_all(engine)
Base.metadata.create_all(engine)
print("dropped:", ", ".join(old.tables) or "nothing", "| created:", ", ".join(Base.metadata.tables))
