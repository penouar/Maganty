"""In-app notifications (phase 1: replaces SMS).

Every notification is a row in the recipient's inbox and is pushed live (SSE) to any open app.
The preview (title + body) names the category and WHY it needs attention, without sensitive detail
(no readings, no medical context, no location): those are only in the alert details, after sign-in."""
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import clock, realtime
from .agent import guardrails
from .config import get_settings
from .models import Action, Alert, Notification, StopReason, User

# reason keys -> English text (the apps translate the keys themselves)
REASON_TEXT = {
    "pressed_emergency": "pressed the emergency button",
    "asked_for_help": "said they don't feel well",
    "fall_detected": "the watch detected a fall",
    "low_oxygen": "low oxygen reading",
    "unusual_heart_rate": "unusual heart reading",
    "no_answer": "did not answer the check-in",
    "not_sure": "was not sure how they feel",
    "emergency_symptom": "reported an emergency symptom",
    "symptoms": "reported symptoms",
    "no_caregiver_confirmed": "nobody confirmed in time",
}


def reason_keys(alert: Alert) -> list[str]:
    s = get_settings()
    r, keys = alert.trigger_reading, []
    if alert.trigger_source == "sos":
        keys.append("pressed_emergency")
    elif alert.trigger_source == "manual":
        keys.append("asked_for_help")
    elif alert.trigger_source == "fall":
        keys.append("fall_detected")
    if r.oxygen < s.spo2_low:
        keys.append("low_oxygen")
    elif r.heart_rate > s.hr_high or r.heart_rate < s.hr_low:
        keys.append("unusual_heart_rate")
    answers = [q.answer for q in alert.questions if q.answer]
    if alert.stop_reason == StopReason.no_answer:
        keys.append("no_answer")
    if any(guardrails.is_emergency_answer(a) for a in answers):
        keys.append("emergency_symptom")
    elif any(q.key == "how_feel" and q.answer in ("chest", "dizzy") for q in alert.questions):
        keys.append("symptoms")
    if alert.uncertain:
        keys.append("not_sure")
    if alert.escalated:
        keys.append("no_caregiver_confirmed")
    return keys


def view(n: Notification) -> dict:
    iso = lambda d: clock.aware(d).isoformat() if d else None
    return {"notification_id": n.notification_id, "kind": n.kind, "title": n.title, "body": n.body,
            "data": json.loads(n.data or "{}"), "priority": n.priority, "channel": n.channel,
            "alert_id": n.alert_id, "created_at": iso(n.created_at), "delivered_at": iso(n.delivered_at),
            "seen_at": iso(n.seen_at), "acknowledged_at": iso(n.acknowledged_at)}


def recipient_status(n: Notification) -> str:
    """Only what the recipient's app confirmed."""
    if n.acknowledged_at:
        return "acknowledged"
    if n.seen_at:
        return "seen"
    if n.delivered_at:
        return "delivered"
    return "not_delivered"


async def _create(session: AsyncSession, user_id: int, *, kind: str, title: str, body: str, priority: str,
                  alert: Alert | None, action: Action | None, data: dict) -> Notification:
    n = Notification(user_id=user_id, alert_id=alert.alert_id if alert else None,
                     action_id=action.action_id if action else None, kind=kind, title=title[:200], body=body,
                     data=json.dumps(data), priority=priority, channel="in_app", created_at=clock.now())
    session.add(n)
    await session.flush()
    if action is not None and n not in action.notifications:
        action.notifications.append(n)
    realtime.queue_after_commit(session, user_id, "notification", view(n))
    return n


async def caregivers_of(session: AsyncSession, patient_id: int) -> list[User]:
    """ACCEPTED caregivers only, in the patient's priority order (all are notified at once)."""
    from .links import accepted_caregivers
    return [u for u, _ in await accepted_caregivers(session, patient_id)]


async def notify_alert(session: AsyncSession, alert: Alert, action: Action, *, emergency: bool) -> int:
    """Caregiver alert / emergency alert to ALL caregivers. Returns how many inbox rows were created."""
    name = alert.patient.name
    keys = reason_keys(alert)
    category = "emergency" if emergency else "needs_attention"
    title = f"EMERGENCY: {name}" if emergency else f"{name} needs attention"
    body = (f"{'Emergency' if emergency else 'Needs attention'} - {name}: "
            + ", ".join(REASON_TEXT[k] for k in keys) + ". Open Maganty for details.")
    data = {"patient": name, "category": category, "reasons": keys}
    count = 0
    for cg in await caregivers_of(session, alert.user_id):
        await _create(session, cg.user_id, kind="emergency_alert" if emergency else "caregiver_alert", title=title,
                      body=body, priority="emergency" if emergency else "normal", alert=alert, action=action, data=data)
        count += 1
    return count


async def notify_invitation(session: AsyncSession, caregiver: User, patient: User, link) -> Notification:
    """A patient invites a registered caregiver (they accept or decline in their app)."""
    return await _create(session, caregiver.user_id, kind="invitation", title=f"{patient.name} invites you to be their caregiver",
                         body=f"{patient.name} would like you to receive their alerts. Open Maganty to accept or decline.",
                         priority="normal", alert=None, action=None,
                         data={"patient": patient.name, "category": "invitation", "link_id": link.link_id,
                               "relationship": link.relationship_label})


async def notify_missed_medicine(session: AsyncSession, patient: User, titles: list[str]) -> int:
    """Phase F: repeated missed doses -> the accepted caregivers are told in the app (normal priority)."""
    count = 0
    for cg in await caregivers_of(session, patient.user_id):
        await _create(session, cg.user_id, kind="missed_medicine", title=f"{patient.name} missed medicine doses",
                      body=f"{patient.name} did not confirm {len(titles)} medicine doses in a row. You may want to check in.",
                      priority="normal", alert=None, action=None,
                      data={"patient": patient.name, "category": "missed_medicine", "count": len(titles)})
        count += 1
    return count


async def notify_call_failed(session: AsyncSession, alert: Alert) -> int:
    """NFR2 fallback: the emergency call failed after every try -> high-priority notification to all caregivers."""
    name = alert.patient.name
    data = {"patient": name, "category": "call_failed", "reasons": reason_keys(alert)}
    count = 0
    for cg in await caregivers_of(session, alert.user_id):
        await _create(session, cg.user_id, kind="call_failed", title=f"EMERGENCY: call to 15 failed for {name}",
                      body=f"The automatic emergency call for {name} failed after several tries. Call 15 now.",
                      priority="emergency", alert=alert, action=None, data=data)
        count += 1
    return count


async def mark(session: AsyncSession, user_id: int, alert_id: int, *, seen: bool = False, acknowledged: bool = False) -> None:
    """The recipient opened (seen) or confirmed (acknowledged) an alert: update all their notifications for it.
    Opening or confirming also proves the notification was delivered."""
    now = clock.now()
    rows = (await session.execute(select(Notification).where(
        Notification.user_id == user_id, Notification.alert_id == alert_id))).scalars().all()
    for n in rows:
        n.delivered_at = n.delivered_at or now
        if seen or acknowledged:
            n.seen_at = n.seen_at or now
        if acknowledged:
            n.acknowledged_at = n.acknowledged_at or now
