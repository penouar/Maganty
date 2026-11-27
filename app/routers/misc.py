"""Demo tools: watch simulator, clock fast-forward, reset, and the log of what the system sent."""
import asyncio

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import clock, notify
from ..config import get_settings
from ..db import get_session
from ..models import Notification, User
from ..providers import SimulatedProvider
from ..schemas import SimReadingIn
from ..security import current_patient, current_user
from .patient import ingest_reading
from ..seed import reset_demo

router = APIRouter(tags=["integrations & demo"])


def _demo_only():
    if not get_settings().simulate_providers:
        raise HTTPException(403, "Simulator endpoints are disabled when real providers are on")


@router.post("/simulator/reading", status_code=201)
async def sim_reading(body: SimReadingIn, user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Watch simulator. fast_forward=true pretends the abnormal heart rate already lasted 30+ s."""
    _demo_only()
    bf = get_settings().hr_sustain_seconds + 5 if body.fast_forward else 0
    return await ingest_reading(session, user, body, backfill_seconds=bf)


@router.post("/simulator/skip")
async def sim_skip(seconds: int = 15, user: User = Depends(current_patient)):
    """Demo helper: skip waiting (15 s no-answer, 10 s cancel window, 2 min caregiver confirmation)."""
    _demo_only()
    clock.advance(min(seconds, 600))
    return {"advanced": seconds}


@router.get("/simulator/outbox")
async def outbox(user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Demo log: simulated emergency calls + in-app notifications with their confirmed status."""
    _demo_only()
    rows = (await session.execute(select(Notification, User.name).join(User, User.user_id == Notification.user_id)
                                  .order_by(Notification.notification_id.desc()).limit(30))).all()
    notes = [{"type": "in_app", "to": name, "title": n.title, "body": n.body, "priority": n.priority,
              "status": notify.recipient_status(n), "at": clock.aware(n.created_at).isoformat()} for n, name in reversed(rows)]
    return notes + SimulatedProvider.outbox[-30:]


_reset_lock = asyncio.Lock()


@router.post("/simulator/reset")
async def sim_reset(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Demo helper: start a fresh demo. Deletes all alerts, readings and messages; keeps the accounts
    and restores the demo patient's caregivers, medical plan and settings."""
    _demo_only()
    async with _reset_lock:  # two resets at once would both re-insert the caregiver links
        await reset_demo(session)
    return {"reset": True}
