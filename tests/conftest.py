import os

# Must be set before the app is imported. Default = SQLite (no setup needed).
# Use real PostgreSQL with:  TEST_DATABASE_URL=postgresql+asyncpg://maganty:maganty@localhost:5432/maganty_test pytest
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite+aiosqlite:///./test.db")
os.environ["SEED_DEMO_DATA"] = "true"  # demo accounts allowed (seeded by the fixture, not at startup)
os.environ["DEV_TOOLS"] = "true"
os.environ["MODEL_PROVIDER"] = "mock"
os.environ["BCRYPT_ROUNDS"] = "4"

import httpx
import pytest
import pytest_asyncio

from app import clock
from app.agent import orchestrator as orch
from app.agent.model_interface import MockModel
from app.config import get_settings
from app.db import Base, get_engine, get_sessionmaker, reset_engine
from app.main import app
from app.providers import SimulatedProvider, set_provider
from app.security import limiter
from app.seed import DEMO_PASSWORD, seed_demo


@pytest_asyncio.fixture
async def env():
    clock.reset()  # before seeding: a previous test's fast-forward must not leak into the seeded timestamps
    await reset_engine()
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with get_sessionmaker()() as s:
        await seed_demo(s)
    clock.reset()
    limiter.reset()
    SimulatedProvider.reset()
    set_provider(None)
    orch.set_model(MockModel())
    get_settings().sim_call_failures = 0
    yield
    await reset_engine()


class Client:
    def __init__(self):
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test/api")

    async def login(self, email: str) -> dict:
        r = await self.http.post("/auth/login", json={"email": email, "password": DEMO_PASSWORD})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    async def tick(self, seconds: float = 0):
        if seconds:
            clock.advance(seconds)
        async with get_sessionmaker()() as s:
            await orch.tick(s)


@pytest_asyncio.fixture
async def api(env):
    c = Client()
    c.aalia = await c.login("aalia@maganty.demo")
    c.samira = await c.login("samira@maganty.demo")
    c.samir = await c.login("samir@maganty.demo")
    yield c
    await c.http.aclose()


async def trigger(api, hr=130, spo2=97, headers=None):
    r = await api.http.post("/dev/reading", json={"heart_rate": hr, "oxygen": spo2, "fast_forward": True,
                                                        "latitude": 33.57, "longitude": -7.58}, headers=headers or api.aalia)
    assert r.status_code == 201, r.text
    return r.json()


async def state(api):
    return (await api.http.get("/alerts/state", headers=api.aalia)).json()


async def answer(api, value):
    st = await state(api)
    q = st["alert"]["question"]
    r = await api.http.post(f"/alerts/{st['alert']['alert_id']}/answer", json={"qa_id": q["qa_id"], "answer": value},
                            headers=api.aalia)
    assert r.status_code == 200, r.text
    return r.json()


async def notes(kind=None):
    """In-app notifications (all recipients), oldest first, as the API shows them."""
    from sqlalchemy import select
    from app import notify
    from app.models import Notification
    async with get_sessionmaker()() as s:
        rows = (await s.execute(select(Notification).order_by(Notification.notification_id))).scalars().all()
    return [notify.view(n) for n in rows if kind is None or n.kind == kind]
