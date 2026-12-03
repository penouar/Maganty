"""Patient app endpoints: readings from the watch, the check-in conversation, status."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import clock, views
from ..agent import orchestrator as orch
from ..config import get_settings
from ..db import get_session
from ..models import Alert, MonitoringPause, Reading, User
from ..rules import reading_reason, should_trigger
from ..schemas import AnswerIn, ApproveIn, ReadingIn, SpeakingIn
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
    backfill = []
    if backfill_seconds:  # simulator fast-forward: pretend the abnormal value lasted that long
        for sec in range(backfill_seconds, 0, -5):
            backfill.append(Reading(user_id=user.user_id, heart_rate=body.heart_rate, oxygen=body.oxygen,
                                    time=now - timedelta(seconds=sec), latitude=body.latitude, longitude=body.longitude))
        session.add_all(backfill)
    r = Reading(user_id=user.user_id, heart_rate=body.heart_rate, oxygen=body.oxygen, time=now,
                latitude=body.latitude, longitude=body.longitude)
    session.add(r)
    await session.flush()
    if backfill:
        # "it already lasted N seconds" replaces whatever the simulator sent during those seconds
        # (otherwise a normal demo reading sent just before would break the sustained-HR check)
        recent = [*backfill, r]
    else:
        recent = list((await session.execute(select(Reading).where(
            Reading.user_id == user.user_id, Reading.time >= now - timedelta(minutes=2)).order_by(Reading.time))).scalars().all())
    triggered, alert = False, None
    paused = await session.get(MonitoringPause, user.user_id) is not None
    if not paused and body.event == "fall":  # a fall starts a check-in at once (no 5-min cool-down)
        alert = await orch.start_check_in(session, user, r, "fall")
        triggered = alert is not None
    elif not paused and should_trigger(recent, r, now, s):
        alert = await orch.start_check_in(session, user, r, "watch")
        triggered = alert is not None
    await session.commit()
    return {"reading_id": r.reading_id, "abnormal_reason": reading_reason(r.heart_rate, r.oxygen, s),
            "triggered": triggered, "alert_id": alert.alert_id if alert else None, "paused": paused}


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
    lang = await orch._lang(session, user.user_id)
    names = {u.user_id: u.name for u in (await session.execute(select(User))).scalars()}
    rows = (await session.execute(orch._alert_query().where(Alert.user_id == user.user_id)
                                  .order_by(Alert.alert_id.desc()).limit(20))).scalars().all()
    return [{"alert_id": a.alert_id, "time": clock.aware(a.time).isoformat(), "outcome": a.outcome.value if a.outcome else None,
             "stop_reason": a.stop_reason.value if a.stop_reason else None, "state": a.state.value,
             "questions": [{"question": q.question, "answer": q.answer} for q in a.questions],
             "actions": [views.action_view(x, lang, names) for x in a.actions]} for a in rows]
