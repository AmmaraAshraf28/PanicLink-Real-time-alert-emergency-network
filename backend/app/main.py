"""PanicLink backend. Run from the backend folder:
    uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
import logging
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import models  # noqa: F401  (registers the six tables)
from .database import Base, SessionLocal, engine
from .routes import admin, alerts, auth, groups, internal, system

log = logging.getLogger("paniclink")


def expiry_loop():
    """The server acting as global admin: every 10 minutes, expire active alerts older than 12 hours."""
    while True:
        time.sleep(600)
        try:
            with SessionLocal() as db:
                n = admin.expire_old_alerts(db)
                if n:
                    log.warning("expired %d old alert(s)", n)
        except Exception as e:                       # database down: try again next round
            log.warning("expiry skipped: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)                # creates the six tables if they don't exist
    threading.Thread(target=expiry_loop, daemon=True).start()
    yield


app = FastAPI(title="PanicLink", version="1.0", lifespan=lifespan)


def fail(status: int, message):
    return JSONResponse(status_code=status, content={"success": False, "data": None, "error": message})


@app.exception_handler(RequestValidationError)
async def on_validation_error(request, exc):
    # FastAPI's default is 422; the project wants 400. We list which fields were wrong.
    problems = []
    for e in exc.errors():
        if e.get("type") == "json_invalid":
            problems.append("request body is not valid JSON")
            continue
        field = ".".join(str(p) for p in e["loc"] if p != "body") or "body"
        problems.append(f"{field}: {e['msg']}")
    return fail(400, "Invalid input: " + "; ".join(problems))


@app.exception_handler(StarletteHTTPException)
async def on_http_error(request, exc):
    return fail(exc.status_code, exc.detail)        # 401, 403, 404 ... keep the same JSON shape


@app.exception_handler(Exception)
async def on_server_error(request, exc):
    log.exception("unexpected error")
    return fail(500, "Internal server error")


for r in (system, auth, groups, alerts, internal, admin):
    app.include_router(r.router, prefix="/api/v1")
