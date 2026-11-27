from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from .. import views
from ..agent import orchestrator as orch
from ..db import get_session
from sqlalchemy import select

from ..models import Action, CaregiverLink, MonitoringPause, Reading, ReplyKind, Tool, User
from ..security import current_caregiver, token_claims

router = APIRouter(prefix="/caregiver", tags=["caregiver"])


def _check_link_scope(claims: dict, alert) -> None:
    """A magic-link token (from the SMS) only opens the alert it was issued for."""
    if claims.get("kind") == "link":
        ids = {a.action_id for a in alert.actions}
        if claims.get("action") not in ids:
            raise HTTPException(403, "This link is only valid for its own alert")


async def _visible(session, alert_id: int, cg: User):
    alert = await orch.load_alert(session, alert_id)
    if not alert or not any(n.caregiver_id == cg.user_id for a in alert.actions for n in a.notifications):
        raise HTTPException(404, "Alert not found")  # only caregivers who were actually notified can see it
    return alert


@router.get("/patients")
async def my_patients(cg: User = Depends(current_caregiver), session: AsyncSession = Depends(get_session)):
    """The people this caregiver looks after: latest reading and whether monitoring is paused."""
    rows = (await session.execute(select(User).join(CaregiverLink, CaregiverLink.patient_id == User.user_id)
                                  .where(CaregiverLink.caregiver_id == cg.user_id).order_by(User.user_id))).scalars().all()
    out = []
    for p in rows:
        r = (await session.execute(select(Reading).where(Reading.user_id == p.user_id)
                                   .order_by(Reading.time.desc()).limit(1))).scalar_one_or_none()
        out.append({"user_id": p.user_id, "name": p.name, "phone": p.phone,
                    "paused": await session.get(MonitoringPause, p.user_id) is not None,
                    "latest_reading": views.reading_view(r)})
    return out


@router.get("/alerts")
async def my_alerts(claims: dict = Depends(token_claims), cg: User = Depends(current_caregiver),
                    session: AsyncSession = Depends(get_session)):
    out = []
    for a in await views.caregiver_alerts(session, cg.user_id):
        if claims.get("kind") == "link" and claims.get("action") not in {x.action_id for x in a.actions}:
            continue
        v = await views.caregiver_alert_view(session, a, cg.user_id)
        out.append({k: v[k] for k in ("alert_id", "category", "preview", "time", "state", "status")})
    return out


@router.get("/alerts/{alert_id}")
async def alert_details(alert_id: int, claims: dict = Depends(token_claims), cg: User = Depends(current_caregiver),
                        session: AsyncSession = Depends(get_session)):
    """Opening the details marks the alert as 'seen' by this caregiver."""
    alert = await _visible(session, alert_id, cg)
    _check_link_scope(claims, alert)
    action = next((a for a in alert.actions if a.tool == Tool.send_caregiver_alert
                   and any(n.caregiver_id == cg.user_id for n in a.notifications)), None)
    if action:
        await orch.caregiver_event(session, action, cg.user_id, ReplyKind.seen)
        alert = await orch.load_alert(session, alert_id)
    return await views.caregiver_alert_view(session, alert, cg.user_id)


@router.post("/alerts/{alert_id}/confirm")
async def confirm(alert_id: int, claims: dict = Depends(token_claims), cg: User = Depends(current_caregiver),
                  session: AsyncSession = Depends(get_session)):
    """First confirmation = 'notification received'. One caregiver is enough to stop the 2-minute countdown."""
    alert = await _visible(session, alert_id, cg)
    _check_link_scope(claims, alert)
    action = next((a for a in alert.actions if a.tool == Tool.send_caregiver_alert
                   and any(n.caregiver_id == cg.user_id for n in a.notifications)), None)
    if not action:
        raise HTTPException(404, "No notification to confirm")
    await orch.caregiver_event(session, action, cg.user_id, ReplyKind.acknowledged)
    alert = await orch.load_alert(session, alert_id)
    return await views.caregiver_alert_view(session, alert, cg.user_id)
