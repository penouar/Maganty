"""In-app notification inbox + live stream (Server-Sent Events). Works for every role."""
import asyncio
from typing import Literal

from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .. import clock, notify, realtime
from ..agent import orchestrator as orch
from ..config import get_settings
from ..db import get_session, get_sessionmaker
from ..models import Action, Notification, User
from ..security import current_user, make_stream_ticket, user_from_token

router = APIRouter(prefix="/notifications", tags=["notifications"])


class PresenceIn(BaseModel):
    notifications: Literal["granted", "denied", "default", "unsupported"]


@router.post("/presence")
async def presence(body: PresenceIn, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """The app reports whether the browser allows notifications (shown to the patient as caregiver reachability)."""
    user.notif_permission = body.notifications
    await session.commit()
    return {"notifications": user.notif_permission}


@router.post("/test", status_code=201)
async def test_notification(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Send myself a test notification: proves the whole chain (inbox + live push + this device) works."""
    n = await notify._create(session, user.user_id, kind="test", title="Maganty test notification",
                             body="If you can read this, notifications reach this device.", priority="normal",
                             alert=None, action=None, data={"category": "test"})
    await session.commit()
    return notify.view(n)


@router.get("")
async def inbox(limit: int = 50, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """The user's notifications, newest first, and how many are unread (not opened yet). Survives reloads."""
    rows = (await session.execute(select(Notification).where(Notification.user_id == user.user_id)
                                  .order_by(Notification.notification_id.desc()).limit(min(limit, 200)))).scalars().all()
    unread = (await session.execute(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.user_id, Notification.seen_at.is_(None)))).scalar_one()
    return {"unread": unread, "items": [notify.view(n) for n in rows]}


async def _own(session: AsyncSession, notification_id: int, user: User) -> Notification:
    n = await session.get(Notification, notification_id)
    if n is None or n.user_id != user.user_id:
        raise HTTPException(404, "Notification not found")
    return n


@router.post("/{notification_id}/delivered")
async def delivered(notification_id: int, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Sent by the recipient's app when it receives the notification (the only proof of delivery)."""
    n = await _own(session, notification_id, user)
    if n.delivered_at is None:
        n.delivered_at = clock.now()
        if n.action_id:
            act = await session.get(Action, n.action_id, options=[selectinload(Action.notifications), selectinload(Action.replies)])
            orch.refresh_status(act)
        await session.commit()
    return notify.view(n)


@router.post("/{notification_id}/seen")
async def seen(notification_id: int, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """For notifications without an alert. Opening an alert's details marks its notifications seen."""
    n = await _own(session, notification_id, user)
    now = clock.now()
    n.delivered_at = n.delivered_at or now
    n.seen_at = n.seen_at or now
    await session.commit()
    return notify.view(n)


@router.post("/stream-ticket")
async def stream_ticket(user: User = Depends(current_user)):
    """A 60-second ticket for GET /notifications/stream (keeps the access token out of URLs and logs)."""
    return {"ticket": make_stream_ticket(user), "expires_in": 60}


@router.get("/stream")
async def stream(request: Request, ticket: str = Query(..., description="from POST /notifications/stream-ticket")):
    """Live notifications. On connect, every not-yet-delivered notification is sent again so the app can
    acknowledge it; then new ones arrive as they are created. A comment line every 15 s keeps proxies open."""
    async with get_sessionmaker()() as session:
        user = await user_from_token(ticket, session, kind="stream")
        pending = (await session.execute(select(Notification).where(
            Notification.user_id == user.user_id, Notification.delivered_at.is_(None))
            .order_by(Notification.notification_id))).scalars().all()
        backlog = [notify.view(n) for n in pending]
    q = realtime.subscribe(user.user_id)
    beat = get_settings().sse_heartbeat_seconds

    async def events():
        try:
            yield "retry: 3000\n\n"
            for v in backlog:
                yield realtime.format_event("notification", v)
            while True:
                if await request.is_disconnected():
                    break
                try:
                    yield await asyncio.wait_for(q.get(), timeout=beat)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            realtime.unsubscribe(user.user_id, q)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"})
