"""Patient app endpoints: readings from the watch, the check-in conversation, status."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import baseline, clock, i18n, notify, views
from ..agent import orchestrator as orch
from ..config import get_settings
from ..db import get_session
from ..models import Alert, AlertFeedback, AlertState, MonitoringPause, Reading, User
from ..rules import implausible, reading_reason, should_trigger
from ..schemas import AnswerIn, ApproveIn, FeedbackIn, ReadingIn, SpeakingIn
from ..security import current_patient

router = APIRouter(tags=["patient"])


async def _own_alert(session: AsyncSession, user: User, alert_id: int) -> Alert:
    a = await orch.load_alert(session, alert_id, lock=True)  # serialise double taps / two tabs
    if not a or a.user_id != user.user_id:
        raise HTTPException(404, "Alert not found")
    return a


def _wrap(coro_exc):
    return HTTPException(409, str(coro_exc))


async def ingest_reading(session: AsyncSession, user: User, body: ReadingIn, *, backfill_seconds: int = 0):
    s = get_settings()
    now = clock.now()
    # phase F: a reading kept on the phone while offline arrives later with its original time
    measured = clock.aware(body.measured_at) if body.measured_at else now
    if measured > now + timedelta(seconds=60) or measured < now - timedelta(hours=s.offline_max_hours):
        raise HTTPException(422, "measured_at is in the future or too old")
    stale = (now - measured).total_seconds() > s.stale_reading_seconds
    backfill = []
    if backfill_seconds:  # simulator fast-forward: pretend the abnormal value lasted that long
        for sec in range(backfill_seconds, 0, -5):
            backfill.append(Reading(user_id=user.user_id, heart_rate=body.heart_rate, oxygen=body.oxygen,
                                    time=now - timedelta(seconds=sec), latitude=body.latitude, longitude=body.longitude))
        session.add_all(backfill)
    previous = (await session.execute(select(Reading).where(Reading.user_id == user.user_id, Reading.implausible.is_(False))
                                      .order_by(Reading.time.desc()).limit(1))).scalar_one_or_none()
    r = Reading(user_id=user.user_id, heart_rate=body.heart_rate, oxygen=body.oxygen, time=measured,
                latitude=body.latitude, longitude=body.longitude, queued=body.measured_at is not None)
    session.add(r)
    await session.flush()
    paused = await session.get(MonitoringPause, user.user_id) is not None
    base = {"reading_id": r.reading_id, "abnormal_reason": reading_reason(r.heart_rate, r.oxygen, s), "triggered": False,
            "alert_id": None, "paused": paused, "remeasure": False, "stale": stale}
    if stale:  # sent late after being offline: kept for the history and the trend, too old to act on
        await session.commit()
        return base
    force = False
    if not backfill and body.event != "fall" and implausible(r.heart_rate, r.oxygen, previous, measured, s):
        odd_before = (await session.execute(select(Reading.reading_id).where(
            Reading.user_id == user.user_id, Reading.implausible.is_(True), Reading.reading_id != r.reading_id,
            Reading.time >= measured - timedelta(seconds=s.remeasure_window_seconds)).limit(1))).first()
        if odd_before is None:  # first odd value: measure again before doing anything
            r.implausible = True
            await session.commit()
            return {**base, "remeasure": True}
        force = True  # a second odd value in a row: do not wait any longer (cautious)
    if backfill:
        # "it already lasted N seconds" replaces whatever the simulator sent during those seconds
        # (otherwise a normal demo reading sent just before would break the sustained-HR check)
        recent = [*backfill, r]
    else:
        recent = list((await session.execute(select(Reading).where(
            Reading.user_id == user.user_id, Reading.implausible.is_(False),
            Reading.time >= now - timedelta(minutes=2)).order_by(Reading.time))).scalars().all())
    triggered, alert = False, None
    if not paused and body.event == "fall":  # a fall starts a check-in at once (no 5-min cool-down)
        alert = await orch.start_check_in(session, user, r, "fall")
        triggered = alert is not None
    elif not paused and (force or should_trigger(recent, r, now, s)):
        alert = await orch.start_check_in(session, user, r, "watch")
        triggered = alert is not None
    await session.commit()
    return {**base, "triggered": triggered, "alert_id": alert.alert_id if alert else None}


@router.post("/readings", status_code=201)
async def post_reading(body: ReadingIn, user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """The watch sends heart rate + oxygen. The rules check (no AI) decides whether to start a check-in."""
    return await ingest_reading(session, user, body)


@router.get("/alerts/state")
async def state(user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    return await views.patient_state(session, user)


@router.post("/alerts/manual", status_code=201)
async def ask_for_help(user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """FR1: the patient asks to talk to the assistant (big button)."""
    last = (await session.execute(select(Reading).where(Reading.user_id == user.user_id)
                                  .order_by(Reading.time.desc()).limit(1))).scalar_one_or_none()
    if last is None:
        raise HTTPException(409, "No reading yet - connect the watch first")
    alert = await orch.start_check_in(session, user, last, "manual")
    return {"alert_id": alert.alert_id}


@router.post("/alerts/sos", status_code=201)
async def emergency_button(user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """"Emergency 15" button: straight to the emergency flow (10 s cancel window, then call + caregivers)."""
    last = (await session.execute(select(Reading).where(Reading.user_id == user.user_id)
                                  .order_by(Reading.time.desc()).limit(1))).scalar_one_or_none()
    if last is None:
        raise HTTPException(409, "No reading yet - connect the watch first")
    await orch.patient_sos(session, user, last)
    return await views.patient_state(session, user)


@router.post("/alerts/{alert_id}/answer")
async def answer(alert_id: int, body: AnswerIn, user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    a = await _own_alert(session, user, alert_id)
    try:
        await orch.submit_answer(session, a, body.qa_id, body.answer, body.source, body.confidence)
    except ValueError as e:
        raise _wrap(e)
    return await views.patient_state(session, user)


@router.post("/alerts/{alert_id}/speaking")
async def speaking(alert_id: int, body: SpeakingIn, user: User = Depends(current_patient),
                   session: AsyncSession = Depends(get_session)):
    """Voice: the patient started / stopped speaking (or is checking the transcript). Pauses the 15 s countdown,
    at most 30 s per check-in in total."""
    a = await _own_alert(session, user, alert_id)
    try:
        await orch.set_speaking(session, a, body.active)
    except ValueError as e:
        raise _wrap(e)
    return await views.patient_state(session, user)


@router.post("/alerts/{alert_id}/stop")
async def stop(alert_id: int, user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    a = await _own_alert(session, user, alert_id)
    try:
        await orch.stop_by_patient(session, a)
    except ValueError as e:
        raise _wrap(e)
    return await views.patient_state(session, user)


@router.post("/alerts/{alert_id}/approve")
async def approve(alert_id: int, body: ApproveIn, user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    a = await _own_alert(session, user, alert_id)
    try:
        await orch.answer_caregiver_approval(session, a, body.approve)
    except ValueError as e:
        raise _wrap(e)
    return await views.patient_state(session, user)


@router.post("/alerts/{alert_id}/cancel")
async def cancel(alert_id: int, user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    a = await _own_alert(session, user, alert_id)
    try:
        await orch.cancel_emergency(session, a)
    except ValueError as e:
        raise _wrap(e)
    return await views.patient_state(session, user)


@router.get("/alerts/history")
async def history(user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """My past alerts: what happened, WHY (reason keys + my answers + the reading), what was sent, my feedback."""
    lang = await orch._lang(session, user.user_id)
    rows = (await session.execute(orch._alert_query().where(Alert.user_id == user.user_id)
                                  .order_by(Alert.alert_id.desc()).limit(30))).scalars().all()
    ids = [a.alert_id for a in rows]
    recipients = {n.user_id for a in rows for x in a.actions for n in x.notifications}
    names = {u.user_id: u.name for u in (await session.execute(select(User).where(User.user_id.in_(recipients or {-1})))).scalars()}
    fb = {f.alert_id: f for f in (await session.execute(select(AlertFeedback).where(AlertFeedback.alert_id.in_(ids or [-1])))).scalars()}
    return [{"alert_id": a.alert_id, "time": clock.aware(a.time).isoformat(),
             "closed_at": clock.aware(a.closed_at).isoformat() if a.closed_at else None,
             "outcome": a.outcome.value if a.outcome else None, "trigger_source": a.trigger_source,
             "stop_reason": a.stop_reason.value if a.stop_reason else None, "state": a.state.value,
             "uncertain": a.uncertain, "escalated": a.escalated,
             "readings": {"heart_rate": a.trigger_reading.heart_rate, "oxygen": a.trigger_reading.oxygen},
             "reasons": notify.reason_keys(a),
             "message": i18n.relocalize(a.patient_message, lang),
             "questions": [{"key": q.key, "question": q.question, "answer": q.answer, "source": q.answer_source} for q in a.questions],
             "actions": [views.action_view(x, lang, names) for x in a.actions],
             "feedback": ({"verdict": fb[a.alert_id].verdict, "comment": fb[a.alert_id].comment} if a.alert_id in fb else None)}
            for a in rows]


@router.post("/alerts/{alert_id}/feedback")
async def feedback(alert_id: int, body: FeedbackIn, user: User = Depends(current_patient),
                   session: AsyncSession = Depends(get_session)):
    """"This was wrong" (or right) on a FINISHED alert. Stored for review only: it never changes a decision."""
    a = await _own_alert(session, user, alert_id)
    if a.state != AlertState.closed:
        raise HTTPException(409, "You can give feedback once the alert is finished")
    row = (await session.execute(select(AlertFeedback).where(AlertFeedback.alert_id == alert_id))).scalar_one_or_none()
    if row is None:
        row = AlertFeedback(alert_id=alert_id, user_id=user.user_id)
        session.add(row)
    row.verdict, row.comment, row.created_at = body.verdict, body.comment, clock.now()
    await session.commit()
    return {"verdict": row.verdict, "comment": row.comment}


@router.get("/readings/trend")
async def trend(days: int = 7, user: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Daily heart rate (min / average / max) and lowest oxygen for the last N days, plus the personal baseline."""
    days = max(1, min(days, 30))
    since = clock.now() - timedelta(days=days)
    rows = (await session.execute(select(Reading).where(Reading.user_id == user.user_id, Reading.time >= since,
                                                        Reading.implausible.is_(False)).order_by(Reading.time))).scalars().all()
    by_day: dict[str, list[Reading]] = {}
    for r in rows:
        by_day.setdefault(clock.aware(r.time).date().isoformat(), []).append(r)
    out = [{"day": d, "hr_min": min(x.heart_rate for x in rs), "hr_avg": round(sum(x.heart_rate for x in rs) / len(rs)),
            "hr_max": max(x.heart_rate for x in rs), "spo2_min": min(x.oxygen for x in rs), "count": len(rs)}
           for d, rs in sorted(by_day.items())]
    return {"days": out, "baseline": await baseline.personal_baseline(session, user.user_id),
            "limits": {"hr_high": get_settings().hr_high, "hr_low": get_settings().hr_low, "spo2_low": get_settings().spo2_low}}
