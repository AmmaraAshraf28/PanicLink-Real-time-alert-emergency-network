import logging
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from .database import SessionLocal
from .routes import admin, alerts, auth, groups, internal, system
from .deps import server_check
from .upgrade import prepare_tables

log = logging.getLogger("paniclink")


def expiry_loop():
    while True:
        time.sleep(600)
        try:
            with SessionLocal() as db:
                n = admin.expire_old_alerts(db)
                if n:
                    log.warning("expired %d old alert(s)", n)
        except Exception as e:
            log.warning("expiry skipped: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    prepare_tables()
    threading.Thread(target=expiry_loop, daemon=True).start()
    yield


app = FastAPI(title="PanicLink", version="1.0", lifespan=lifespan)


def fail(status: int, message):
    return JSONResponse(status_code=status, content={"success": False, "data": None, "error": message})


@app.middleware("http")
async def server_admin_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/v1/admin"):
        verdict = server_check(request)
        if verdict is not None:
            return fail(*verdict)
    return await call_next(request)


@app.middleware("http")
async def log_client(request: Request, call_next):
    response = await call_next(request)
    print(f"client={request.client.host} x-real-ip={request.headers.get('x-real-ip', '-')} "
          f"{request.method} {request.scope['raw_path'].decode()} {response.status_code}", flush=True)
    return response


@app.exception_handler(RequestValidationError)
async def on_validation_error(request, exc):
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
    return fail(exc.status_code, exc.detail)


@app.exception_handler(IntegrityError)
async def on_duplicate(request, exc):
    return fail(400, "Already exists")


@app.exception_handler(Exception)
async def on_server_error(request, exc):
    log.exception("unexpected error")
    return fail(500, "Internal server error")


for r in (system, auth, groups, alerts, internal, admin):
    app.include_router(r.router, prefix="/api/v1")
