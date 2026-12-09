"""Deletes ALL PanicLink tables and data, then creates empty tables with the current models.
Use it once after updating the code (the table columns changed) or to start a demo from zero.
Run from the backend folder, with uvicorn stopped:
    python reset_db.py --yes"""
import sys

from sqlalchemy import MetaData

from app import models  # noqa: F401
from app.database import Base, engine

if "--yes" not in sys.argv:
    sys.exit(__doc__)
old = MetaData()
old.reflect(engine)                 # every table that exists now, also ones from older versions of the code
old.drop_all(engine)
Base.metadata.create_all(engine)
print("dropped:", ", ".join(old.tables) or "nothing", "| created:", ", ".join(Base.metadata.tables))
