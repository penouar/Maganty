import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select, text

from . import clock, logs, reminders
from .agent import orchestrator as orch
from .config import get_settings
from .db import get_engine, get_sessionmaker
from .i18n import LANGS
from .migrate import migrate
from .models import Alert, Reading
from .routers import auth, caregiver, dev, doctor, invites, notifications, patient, setup
from .seed import seed_demo

log = logging.getLogger("maganty")
logs.configure(get_settings().log_format, get_settings().log_level)


async def scheduler_loop():
    """Every second: handle whatever deadline is due (15 s no-answer, 10 s cancel window,
    2 min caregiver confirmation, call retries). Every 30 s: reminders (phase F) - in their own session and
    try block, so a reminder problem can never stop the safety deadlines."""
    n = 0
    while True:
        try:
            async with get_sessionmaker()() as session:
                await orch.tick(session)
        except asyncio.CancelledError:
            raise
        except Exception:  # never let the safety loop die
            log.exception("scheduler tick failed")
        if n % 30 == 0:
            try:
                async with get_sessionmaker()() as session:
                    await reminders.sweep(session)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("reminder sweep failed")
        n += 1
        await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = get_engine()
    for attempt in range(30):  # wait for Postgres when started by docker compose
        try:
            await migrate(engine)  # Alembic: creates / upgrades the schema, keeps existing data
            break
        except Exception as e:
            log.warning("database not ready (%s), retrying...", e)
            await asyncio.sleep(1)
    else:
        raise RuntimeError("database unreachable")
    async with get_sessionmaker()() as session:  # restore the demo clock (lost on restart / Render sleep)
        for col in (Reading.time, Alert.time, Alert.closed_at):
            clock.not_before((await session.execute(select(func.max(col)))).scalar())
    if get_settings().seed_demo_data and not get_settings().demo_enabled:
        log.warning("SEED_DEMO_DATA is ignored in production mode (demo accounts have a published password)")
    if get_settings().demo_enabled:
        async with get_sessionmaker()() as session:
            await seed_demo(session)
    task = asyncio.create_task(scheduler_loop())
    yield
    task.cancel()
    await engine.dispose()


app = FastAPI(title="Maganty API", version="1.0.0",
              description="Heart-alert system: rules check (no AI) -> check-in (the model only proposes) -> guardrails "
                          "-> approval gate -> caregiver alert / simulated emergency call. Prototype, not a medical device.",
              lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

api = APIRouter(prefix="/api")
for r in (auth.router, setup.router, patient.router, caregiver.router, doctor.router, invites.router, notifications.router,
          dev.router):
    api.include_router(r)


@api.get("/health", tags=["meta"])
async def api_health():
    return await health()


@api.get("/config", tags=["meta"])
async def public_config():
    """What the app needs to know before sign-in (no secrets)."""
    s = get_settings()
    return {"app_env": s.app_env, "dev_tools": s.dev_tools_enabled, "languages": list(LANGS),
            "model_provider": s.model_provider, "demo_accounts": s.demo_enabled,
            "password_min": 10, "show_reset_link": s.show_reset_link}


app.include_router(api)


@app.get("/health", tags=["meta"])
async def health():
    """Liveness + database check (Render's health check uses /health): 503 if the database does not answer."""
    s = get_settings()
    out = {"status": "ok", "env": s.app_env, "model": s.model_provider, "dev_tools": s.dev_tools_enabled, "db": "ok"}
    try:
        async with get_sessionmaker()() as session:
            await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=3)
    except Exception:  # noqa: BLE001
        log.warning("health check: database unreachable")
        return JSONResponse({**out, "status": "degraded", "db": "down"}, status_code=503)
    return out


@app.middleware("http")
async def security_headers(request: Request, call_next):
    # the API documentation exists only outside production (it maps every endpoint for an attacker)
    if get_settings().app_env == "production" and request.url.path in ("/api/docs", "/api/openapi.json", "/api/docs/oauth2-redirect"):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    resp = await call_next(request)
    h = resp.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("Referrer-Policy", "same-origin")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Permissions-Policy", "microphone=(self), geolocation=(self), camera=()")
    if not request.url.path.startswith("/api/docs"):
        h.setdefault("Content-Security-Policy",
                     "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                     "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
    return resp


# ------------------------------------------------------------------------------------------- the app (SPA)
_DIST = (Path(__file__).parent / "static" / "dist").resolve()
if (_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

_TYPES = {".webmanifest": "application/manifest+json", ".js": "text/javascript", ".png": "image/png", ".svg": "image/svg+xml"}


@app.get("/{path:path}", include_in_schema=False)
async def spa(path: str):
    """Every non-API GET path serves the single-page app (so deep links like /patient/watch work on reload).
    Top-level files of the build (manifest, service worker, icons) are served as themselves."""
    if path == "api" or path.startswith("api/"):
        raise HTTPException(404, "Not found")
    if path:
        f = (_DIST / path).resolve()
        if f.is_file() and _DIST in f.parents and f.name != "index.html":
            headers = {"Cache-Control": "no-cache"} if f.name == "sw.js" else {}
            if f.name == "sw.js":
                headers["Service-Worker-Allowed"] = "/"
            return FileResponse(f, media_type=_TYPES.get(f.suffix), headers=headers)
    index = _DIST / "index.html"
    if not index.is_file():
        return PlainTextResponse("The app is not built. Run: cd frontend && npm ci && npm run build", status_code=503)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})


app.add_middleware(logs.AccessLog)  # outermost: logs every request's path (never its query string)
