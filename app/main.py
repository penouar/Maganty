import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from sqlalchemy import func, select
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import clock
from .agent import orchestrator as orch
from .config import get_settings
from .db import Base, get_engine, get_sessionmaker
from .models import Alert, Reading
from .routers import auth, caregiver, misc, patient, setup, product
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
                if conn.dialect.name == "postgresql":  # tables created before alerts could start without a reading
                    await conn.exec_driver_sql("ALTER TABLE alerts ALTER COLUMN trigger_reading_id DROP NOT NULL")
                elif conn.dialect.name == "sqlite":  # SQLite cannot drop NOT NULL: rebuild the table once, keeping rows
                    cols = (await conn.exec_driver_sql("PRAGMA table_info(alerts)")).fetchall()
                    if any(c[1] == "trigger_reading_id" and c[3] for c in cols):
                        names = ", ".join(c[1] for c in cols)
                        await conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
                        await conn.exec_driver_sql("ALTER TABLE alerts RENAME TO alerts_old")
                        for (ix,) in (await conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='index' "
                                                                 "AND tbl_name='alerts_old' AND name NOT LIKE 'sqlite_%'")).fetchall():
                            await conn.exec_driver_sql(f'DROP INDEX "{ix}"')
                        await conn.run_sync(lambda c: Base.metadata.tables["alerts"].create(c))
                        await conn.exec_driver_sql(f"INSERT INTO alerts ({names}) SELECT {names} FROM alerts_old")
                        await conn.exec_driver_sql("DROP TABLE alerts_old")
            break
        except Exception as e:
            log.warning("database not ready (%s), retrying...", e)
            await asyncio.sleep(1)
    else:
        raise RuntimeError("database unreachable")
    async with get_sessionmaker()() as session:  # restore the demo clock (lost on restart / Render sleep)
        for col in (Reading.time, Alert.time, Alert.closed_at):
            clock.not_before((await session.execute(select(func.max(col)))).scalar())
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
for r in (auth.router, setup.router, patient.router, caregiver.router, misc.router, product.router):
    app.include_router(r)


@app.get("/health", tags=["meta"])
async def health():
    s = get_settings()
    return {"status": "ok", "model": s.model_provider, "simulated_providers": s.simulate_providers}


@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse("/ui/product/index.html")


_static = Path(__file__).parent / "static"
app.mount("/ui", StaticFiles(directory=_static, html=True), name="ui")
