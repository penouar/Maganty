"""Phase 1: in-app notifications instead of SMS, status honesty, live push, migrations."""
import pytest
from sqlalchemy import select

from app import realtime
from app.config import get_settings
from app.db import get_sessionmaker
from app.models import Notification
from app.providers import SimulatedProvider

from .conftest import notes, state
from .test_flows import approve, calls, to_caregiver_question


async def _waiting(api):
    await to_caregiver_question(api)
    return (await approve(api, True))["alert"]["alert_id"]


async def test_no_sms_or_twilio_left(api):
    s = get_settings()
    assert not any(k.startswith("twilio") for k in s.model_dump())
    assert not hasattr(SimulatedProvider, "send_message")
    r = await api.http.post("/webhooks/twilio/sms-status", data={"MessageSid": "x", "MessageStatus": "delivered"})
    assert r.status_code in (404, 405)
    await _waiting(api)
    assert SimulatedProvider.outbox == []  # the caregiver alert is in-app only; the outbox only holds calls


async def test_seen_and_acknowledged_only_when_the_caregiver_acts(api):
    aid = await _waiting(api)
    inbox = (await api.http.get("/notifications", headers=api.samira)).json()
    assert inbox["unread"] == 1 and inbox["items"][0]["alert_id"] == aid
    assert inbox["items"][0]["delivered_at"] is None and inbox["items"][0]["seen_at"] is None
    # list view does not mark anything; opening the details = seen (and proves delivery)
    await api.http.get("/caregiver/alerts", headers=api.samira)
    assert (await state(api))["alert"]["actions"][0]["status"] == "sent"
    await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samira)
    act = (await state(api))["alert"]["actions"][0]
    assert act["status"] == "seen"
    assert {r["name"]: r["status"] for r in act["recipients"]} == {"Samira": "seen", "Samir": "not_delivered"}
    assert (await api.http.get("/notifications", headers=api.samira)).json()["unread"] == 0
    await api.http.post(f"/caregiver/alerts/{aid}/confirm", headers=api.samira)
    st = await state(api)
    rec = {r["name"]: r["status"] for r in st["alert"]["actions"][0]["recipients"]}
    assert rec == {"Samira": "acknowledged", "Samir": "not_delivered"} and st["alert"]["state"] == "closed"
    n = (await api.http.get("/notifications", headers=api.samira)).json()["items"][0]
    assert n["delivered_at"] and n["seen_at"] and n["acknowledged_at"]


async def test_nobody_connected_still_escalates_after_two_minutes(api):
    await _waiting(api)
    await api.tick(119)
    assert (await state(api))["alert"]["state"] == "awaiting_caregiver" and calls() == []
    await api.tick(2)  # 2 minutes, nobody's app confirmed anything
    st = await state(api)
    assert st["alert"]["state"] == "cancel_window"
    assert all(r["status"] == "not_delivered" for r in st["alert"]["actions"][0]["recipients"])
    await api.tick(11)
    assert len(calls()) == 1  # the existing rule is unchanged


async def test_emergency_notifications_are_high_priority(api):
    await api.http.post("/alerts/sos", headers=api.aalia)
    await api.tick(11)
    em = await notes("emergency_alert")
    assert len(em) == 2 and {n["priority"] for n in em} == {"emergency"}
    assert em[0]["title"].startswith("EMERGENCY") and "pressed the emergency button" in em[0]["body"]
    assert em[0]["data"]["category"] == "emergency" and "pressed_emergency" in em[0]["data"]["reasons"]


async def test_call_failed_notification_opens_the_alert(api):
    get_settings().sim_call_failures = 3
    await api.http.post("/alerts/sos", headers=api.aalia)
    for _ in range(4):
        await api.tick(11)
    failed = (await api.http.get("/notifications", headers=api.samira)).json()["items"]
    cf = next(n for n in failed if n["kind"] == "call_failed")
    assert cf["priority"] == "emergency"
    d = await api.http.get(f"/caregiver/alerts/{cf['alert_id']}", headers=api.samira)
    assert d.status_code == 200 and d.json()["call_status"] == "failed"


async def test_details_show_guidance_pending_clinical_review(api):
    aid = await _waiting(api)
    d = (await api.http.get(f"/caregiver/alerts/{aid}", headers=api.samira)).json()
    assert d["guidance_status"] == "pending clinical review" and d["next_step"]
    assert "unusual_heart_rate" in d["reasons"]


async def test_live_push_only_after_commit(api):
    sid = (await api.http.get("/auth/me", headers=api.samira)).json()["user_id"]
    q = realtime.subscribe(sid)
    try:
        await _waiting(api)
        msg = q.get_nowait()
        assert msg.startswith("event: notification") and '"caregiver_alert"' in msg
        # a rolled-back transaction publishes nothing
        async with get_sessionmaker()() as s:
            realtime.queue_after_commit(s, sid, "notification", {"x": 1})
            await s.rollback()
        assert q.empty()
    finally:
        realtime.unsubscribe(sid, q)
    assert not realtime.is_connected(sid)


async def test_stream_requires_a_short_lived_stream_ticket(api):
    assert (await api.http.get("/notifications/stream", params={"ticket": "nope"})).status_code == 401
    assert (await api.http.get("/notifications/stream")).status_code == 422
    # the normal access token is refused in the URL (it would end up in access logs)
    access = api.samira["Authorization"].split()[1]
    assert (await api.http.get("/notifications/stream", params={"ticket": access})).status_code == 401
    t = (await api.http.post("/notifications/stream-ticket", headers=api.samira)).json()
    assert t["expires_in"] == 60 and t["ticket"]
    # and a stream ticket cannot be used as an access token
    assert (await api.http.get("/notifications", headers={"Authorization": "Bearer " + t["ticket"]})).status_code == 401


async def test_notifications_survive_and_belong_to_their_owner(api):
    await _waiting(api)
    assert len((await api.http.get("/notifications", headers=api.samira)).json()["items"]) == 1
    assert (await api.http.get("/notifications", headers=api.aalia)).json()["items"] == []
    async with get_sessionmaker()() as s:
        assert len((await s.execute(select(Notification))).scalars().all()) == 2


# ---------------------------------------------------------------------------- migrations
@pytest.fixture
def mig_db(tmp_path):
    return f"sqlite+aiosqlite:///{tmp_path / 'mig.db'}"


async def test_migrations_match_the_models(mig_db):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.db import Base
    from app.migrate import migrate

    eng = create_async_engine(mig_db)
    await migrate(eng)
    async with eng.connect() as conn:
        diff = await conn.run_sync(lambda c: compare_metadata(MigrationContext.configure(c), Base.metadata))
    await eng.dispose()
    assert diff == [], diff


async def test_legacy_database_is_stamped_and_upgraded_keeping_data(mig_db):
    """A database created before migrations (like the one on Render) keeps its rows."""
    from alembic import command
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.migrate import alembic_config, migrate

    eng = create_async_engine(mig_db)
    async with eng.begin() as conn:
        await conn.run_sync(lambda c: command.upgrade(alembic_config(c), "0001_baseline"))
        await conn.execute(text("DROP TABLE alembic_version"))  # = created by create_all, never migrated
        await conn.execute(text("INSERT INTO users (user_id, name, role, phone, email, created_at) VALUES (1,'P','patient','1','p@x','2026-01-01'),(2,'C','caregiver','2','c@x','2026-01-01')"))
        await conn.execute(text("INSERT INTO readings (reading_id, user_id, heart_rate, oxygen, time) VALUES (1,1,130,97,'2026-01-01')"))
        await conn.execute(text("INSERT INTO alerts (alert_id, user_id, trigger_reading_id, time, state, trigger_source, step_count, uncertain, escalated) VALUES (1,1,1,'2026-01-01','closed','watch',0,0,0)"))
        await conn.execute(text("INSERT INTO actions (action_id, alert_id, tool, status, time, attempts) VALUES (1,1,'send_caregiver_alert','delivered','2026-01-01',1)"))
        await conn.execute(text("INSERT INTO notifications (notification_id, action_id, caregiver_id, status, sent_at) VALUES (1,1,2,'delivered','2026-01-01')"))
    await migrate(eng)
    async with eng.connect() as conn:
        row = (await conn.execute(text("SELECT user_id, alert_id, kind, channel, delivered_at FROM notifications"))).one()
        ver = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
    await eng.dispose()
    assert row[0] == 2 and row[1] == 1 and row[2] == "caregiver_alert" and row[3] == "sms" and row[4] is not None
    from alembic.script import ScriptDirectory
    assert ver == ScriptDirectory.from_config(alembic_config()).get_current_head()
