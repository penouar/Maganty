"""Provider webhooks + demo simulator (watch simulator, clock fast-forward, outbox)."""
import asyncio

from fastapi import APIRouter, Depends, Form, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .. import clock
from ..agent import orchestrator as orch
from ..config import get_settings
from ..db import get_session
from ..models import Action, Notification, User
from ..providers import SimulatedProvider
from ..schemas import SimReadingIn
from ..security import current_patient, current_user
from .patient import ingest_reading
from ..seed import reset_demo

router = APIRouter(tags=["integrations & demo"])


@router.post("/webhooks/twilio/sms-status")
async def twilio_sms_status(MessageSid: str = Form(...), MessageStatus: str = Form(...),
                            session: AsyncSession = Depends(get_session)):
    """Twilio delivery receipts: delivered / failed. (In production, validate the X-Twilio-Signature.)"""
    n = (await session.execute(select(Notification).where(Notification.provider_sid == MessageSid))).scalar_one_or_none()
    if not n:
        return {"ok": True}
    if MessageStatus in ("delivered", "read"):
        n.status = "delivered"
    elif MessageStatus in ("failed", "undelivered"):
        n.status = "failed"
    act = await session.get(Action, n.action_id, options=[selectinload(Action.notifications), selectinload(Action.replies)])
    orch.refresh_status(act)
    await session.commit()
    return {"ok": True}


def _global_demo_only():
    _demo_only()
    if not get_settings().enable_global_demo_tools:
        raise HTTPException(403, "Global demo tools are disabled in the product app")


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
    _global_demo_only()
    clock.advance(min(max(seconds, 0), 600))
    return {"advanced": seconds}


@router.get("/simulator/outbox")
async def outbox(user: User = Depends(current_patient)):
    """What the simulated phone provider 'sent' (SMS and calls)."""
    _demo_only()
    _global_demo_only()
    return SimulatedProvider.outbox[-30:]


_reset_lock = asyncio.Lock()


@router.post("/simulator/reset")
async def sim_reset(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Demo helper: start a fresh demo. Deletes all alerts, readings and messages; keeps the accounts
    and restores the demo patient's caregivers, medical plan and settings."""
    _demo_only()
    _global_demo_only()
    async with _reset_lock:  # two resets at once would both re-insert the caregiver links
        await reset_demo(session)
    return {"reset": True}
