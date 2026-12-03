"""Caregiver app: patients I follow (accepted links only), invitations, alerts, history when shared."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import links, notify, views
from ..agent import orchestrator as orch
from ..db import get_session
from ..models import CaregiverLink, MonitoringPause, Notification, Reading, ReplyKind, Tool, User
from ..security import current_caregiver, real_now

router = APIRouter(prefix="/caregiver", tags=["caregiver"])


async def _visible(session, alert_id: int, cg: User):
    """Only a caregiver who was notified about this alert AND still follows the patient (accepted link) sees it.
    Removing a caregiver therefore takes effect on their next request."""
    alert = await orch.load_alert(session, alert_id)
    notified = alert and (await session.execute(select(Notification.notification_id).where(
        Notification.alert_id == alert_id, Notification.user_id == cg.user_id).limit(1))).scalar_one_or_none()
    if not notified or not await links.caregiver_link(session, alert.user_id, cg.user_id):
        raise HTTPException(404, "Alert not found")
    return alert


@router.get("/patients")
async def my_patients(cg: User = Depends(current_caregiver), session: AsyncSession = Depends(get_session)):
    """The people this caregiver follows (accepted): latest reading, paused monitoring, what they share with me."""
    rows = (await session.execute(select(User, CaregiverLink).join(CaregiverLink, CaregiverLink.patient_id == User.user_id)
                                  .where(CaregiverLink.caregiver_id == cg.user_id, CaregiverLink.status == links.ACCEPTED,
                                         User.deleted_at.is_(None))
                                  .order_by(User.name, User.user_id))).all()
    out = []
    for p, link in rows:
        r = (await session.execute(select(Reading).where(Reading.user_id == p.user_id)
                                   .order_by(Reading.time.desc()).limit(1))).scalar_one_or_none()
        out.append({"user_id": p.user_id, "name": p.name, "phone": p.phone, "relationship": link.relationship_label,
                    "paused": await session.get(MonitoringPause, p.user_id) is not None,
                    "latest_reading": views.reading_view(r),
                    "shares": {"location": link.share_location, "medical_context": link.share_medical_context,
                               "history": link.share_history}})
    return out


@router.get("/patients/{patient_id}/history")
async def patient_history(patient_id: int, cg: User = Depends(current_caregiver), session: AsyncSession = Depends(get_session)):
    link = await links.caregiver_link(session, patient_id, cg.user_id)
    if not link:
        raise HTTPException(404, "Patient not found")
    if not link.share_history:
        raise HTTPException(403, "This patient does not share their history with you")
    links.log_access(session, patient_id, cg.user_id, "history")
    await session.commit()
    return await views.closed_history(session, patient_id)


@router.post("/patients/{patient_id}/leave", status_code=204)
async def leave(patient_id: int, cg: User = Depends(current_caregiver), session: AsyncSession = Depends(get_session)):
    """Stop following a patient (they see it in their caregiver list)."""
    link = await links.caregiver_link(session, patient_id, cg.user_id)
    if not link:
        raise HTTPException(404, "Patient not found")
    link.status, link.responded_at = links.LinkStatus.removed.value, real_now()
    await session.commit()


# ------------------------------------------------------------------ invitations
def _invite_view(link: CaregiverLink, patient: User) -> dict:
    return {"link_id": link.link_id, "patient": {"user_id": patient.user_id, "name": patient.name},
            "relationship": link.relationship_label,
            "invited_at": link.created_at.isoformat() if link.created_at else None}


@router.get("/invitations")
async def invitations(cg: User = Depends(current_caregiver), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(CaregiverLink, User).join(User, User.user_id == CaregiverLink.patient_id)
                                  .where(CaregiverLink.caregiver_id == cg.user_id, CaregiverLink.status == links.PENDING,
                                         User.deleted_at.is_(None))
                                  .order_by(CaregiverLink.link_id))).all()
    return [_invite_view(link, p) for link, p in rows]


async def _my_invite(session: AsyncSession, link_id: int, cg: User) -> CaregiverLink:
    link = await session.get(CaregiverLink, link_id, with_for_update=True)
    if link is None or link.caregiver_id != cg.user_id or link.status != links.PENDING:
        raise HTTPException(404, "Invitation not found")
    return link


@router.post("/invitations/{link_id}/accept")
async def accept(link_id: int, cg: User = Depends(current_caregiver), session: AsyncSession = Depends(get_session)):
    link = await _my_invite(session, link_id, cg)
    link.status, link.responded_at = links.ACCEPTED, real_now()
    await session.commit()
    return {"status": link.status}


@router.post("/invitations/{link_id}/decline")
async def decline(link_id: int, cg: User = Depends(current_caregiver), session: AsyncSession = Depends(get_session)):
    link = await _my_invite(session, link_id, cg)
    link.status, link.responded_at = links.LinkStatus.declined.value, real_now()
    await session.commit()
    return {"status": link.status}


# ------------------------------------------------------------------ alerts
@router.get("/alerts")
async def my_alerts(cg: User = Depends(current_caregiver), session: AsyncSession = Depends(get_session)):
    out = []
    for a in await views.caregiver_alerts(session, cg.user_id):
        v = await views.caregiver_alert_view(session, a, cg.user_id)
        out.append({k: v[k] for k in ("alert_id", "category", "preview", "time", "state", "status")})
    return out


@router.get("/alerts/{alert_id}")
async def alert_details(alert_id: int, cg: User = Depends(current_caregiver), session: AsyncSession = Depends(get_session)):
    """Opening the details marks this caregiver's notifications for the alert as 'seen'."""
    alert = await _visible(session, alert_id, cg)
    action = next((a for a in alert.actions if a.tool == Tool.send_caregiver_alert
                   and any(n.user_id == cg.user_id for n in a.notifications)), None)
    if action:
        await orch.caregiver_event(session, action, cg.user_id, ReplyKind.seen)
    else:  # e.g. only a "call failed" notification
        await notify.mark(session, cg.user_id, alert_id, seen=True)
        await session.commit()
    alert = await orch.load_alert(session, alert_id)
    links.log_access(session, alert.user_id, cg.user_id, "alert_details", alert_id)
    await session.commit()
    return await views.caregiver_alert_view(session, alert, cg.user_id)


@router.post("/alerts/{alert_id}/on-my-way")
async def on_my_way(alert_id: int, cg: User = Depends(current_caregiver), session: AsyncSession = Depends(get_session)):
    """Phase F: "I'm on my way" - after (or together with) "I'm coming"; the patient sees who is on the way."""
    alert = await _visible(session, alert_id, cg)
    action = next((a for a in alert.actions if a.tool == Tool.send_caregiver_alert
                   and any(n.user_id == cg.user_id for n in a.notifications)), None)
    if not action:
        raise HTTPException(404, "No notification to answer")
    await orch.caregiver_event(session, action, cg.user_id, ReplyKind.acknowledged)
    alert = await orch.load_alert(session, alert_id)
    action = next(a for a in alert.actions if a.action_id == action.action_id)
    await orch.caregiver_event(session, action, cg.user_id, ReplyKind.on_my_way)
    alert = await orch.load_alert(session, alert_id)
    return await views.caregiver_alert_view(session, alert, cg.user_id)


@router.post("/alerts/{alert_id}/confirm")
async def confirm(alert_id: int, cg: User = Depends(current_caregiver), session: AsyncSession = Depends(get_session)):
    """First confirmation = 'notification received'. One caregiver is enough to stop the 2-minute countdown."""
    alert = await _visible(session, alert_id, cg)
    action = next((a for a in alert.actions if a.tool == Tool.send_caregiver_alert
                   and any(n.user_id == cg.user_id for n in a.notifications)), None)
    if not action:
        raise HTTPException(404, "No notification to confirm")
    await orch.caregiver_event(session, action, cg.user_id, ReplyKind.acknowledged)
    alert = await orch.load_alert(session, alert_id)
    return await views.caregiver_alert_view(session, alert, cg.user_id)
