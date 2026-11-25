import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from .agent import orchestrator as orch
from .config import get_settings
from .db import Base, get_engine, get_sessionmaker
from .routers import auth, caregiver, misc, patient, setup
from .seed import seed_demo

log = logging.getLogger("maganty")


async def scheduler_loop():
    """Every second: handle whatever deadline is due (15 s no-answer, 10 s cancel window,
    2 min caregiver confirmation, call retries)."""
    while True:
        try:
            async with get_sessionmaker()() as session:
                await orch.tick(session)
        except asyncio.CancelledError:
            raise
        except Exception:  # never let the safety loop die
            log.exception("scheduler tick failed")
        await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = get_engine()
    for attempt in range(30):  # wait for Postgres when started by docker compose
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            break
        except Exception as e:
            log.warning("database not ready (%s), retrying...", e)
            await asyncio.sleep(1)
    else:
        raise RuntimeError("database unreachable")
    if get_settings().seed_demo_data:
        async with get_sessionmaker()() as session:
            await seed_demo(session)
    task = asyncio.create_task(scheduler_loop())
    yield
    task.cancel()
    await engine.dispose()


app = FastAPI(title="Maganty API", version="0.1.0",
              description="AI-assisted heart-alert system: rules check -> agent check-in -> approval gate -> caregiver alert / emergency call.",
              lifespan=lifespan)
for r in (auth.router, setup.router, patient.router, caregiver.router, misc.router):
    app.include_router(r)


@app.get("/health", tags=["meta"])
async def health():
    s = get_settings()
    return {"status": "ok", "model": s.model_provider, "simulated_providers": s.simulate_providers}


@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse("/ui/index.html")


_static = Path(__file__).parent / "static"
app.mount("/ui", StaticFiles(directory=_static, html=True), name="ui")
