"""Orchestrator: runs the check-in loop and enforces every limit.

Design note: the loop is a persisted state machine, not a long-running coroutine. Every
wait (15 s for an answer, 10 s cancel window, 2 min for a caregiver) is a `deadline_at` on
the alert, and `tick()` handles whatever is due. A restart of the API loses nothing."""
import json
import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .. import links, clock, i18n, notify, voice
from ..config import get_settings
from ..models import (
    Action, ActionStatus, Alert, AlertState, ApprovalDecision, ApprovalMethod, CaregiverLink, CaregiverReply,
    ModelCall, Outcome, PatientSetting, Reading, ReplyKind, StopReason, Tool, User,
)
from . import gate, guardrails, tools
from .model_interface import AgentModel, build_model

log = logging.getLogger("maganty")
_model: AgentModel | None = None


def get_model() -> AgentModel:
    global _model
    if _model is None:
        _model = build_model(get_settings())
    return _model


def set_model(m: AgentModel | None):
    global _model
    _model = m


ACTIVE_STATES = [s for s in AlertState if s != AlertState.closed]


def _alert_query():
    return select(Alert).options(
        selectinload(Alert.questions), selectinload(Alert.actions).selectinload(Action.approval),
        selectinload(Alert.actions).selectinload(Action.notifications),
        selectinload(Alert.actions).selectinload(Action.replies),
        selectinload(Alert.trigger_reading), selectinload(Alert.patient))


async def load_alert(session: AsyncSession, alert_id: int, *, lock: bool = False, skip_locked: bool = False) -> Alert | None:
    """lock=True: SELECT ... FOR UPDATE on the alert row (PostgreSQL; a no-op on SQLite), so two requests or two
    workers can never change the same alert at the same time (double tap, two tabs, a second scheduler)."""
    q = _alert_query().where(Alert.alert_id == alert_id)
    if lock:
        q = q.with_for_update(of=Alert, skip_locked=skip_locked)
    return (await session.execute(q)).scalar_one_or_none()


async def lock_patient(session: AsyncSession, user_id: int) -> None:
    """Serialise "start a check-in" per patient (two readings / taps at once must not open two alerts)."""
    await session.execute(select(PatientSetting.patient_id).where(PatientSetting.patient_id == user_id).with_for_update())


async def active_alert_for(session: AsyncSession, user_id: int) -> Alert | None:
    return (await session.execute(
        _alert_query().where(Alert.user_id == user_id, Alert.state != AlertState.closed)
        .order_by(Alert.alert_id.desc()).limit(1))).scalar_one_or_none()


async def _lang(session: AsyncSession, user_id: int) -> str:
    st = await session.get(PatientSetting, user_id)
    return st.language if st else "darija"


def _msg(alert: Alert, key: str, lang: str, *extra: str) -> str:
    return " ".join([*extra, i18n.t(key, lang)]).strip()


# ---------------------------------------------------------------------------
# start
# ---------------------------------------------------------------------------
async def start_check_in(session: AsyncSession, patient: User, reading: Reading, source: str = "watch") -> Alert | None:
    s = get_settings()
    await lock_patient(session, patient.user_id)
    existing = await active_alert_for(session, patient.user_id)
    if existing:
        return existing
    now = clock.now()
    if source == "watch":  # FR6: no new automatic alert for 5 minutes after a false alarm
        last = (await session.execute(select(Alert).where(
            Alert.user_id == patient.user_id, Alert.outcome == Outcome.false_alarm)
            .order_by(Alert.time.desc()).limit(1))).scalar_one_or_none()
        if last and now - clock.aware(last.closed_at or last.time) < timedelta(seconds=s.false_alarm_cooldown_seconds):
            return None

    alert = Alert(user_id=patient.user_id, trigger_reading_id=reading.reading_id, trigger_source=source,
                  state=AlertState.asking, time=now, latitude=reading.latitude, longitude=reading.longitude)
    session.add(alert)
    await session.flush()
    alert = await load_alert(session, alert.alert_id)

    # "Fetch the facts before asking or deciding" (3 read-only tool calls = 3 steps)
    alert.step_count += 3
    await advance(session, alert)
    await session.commit()
    return alert


# ---------------------------------------------------------------------------
# the loop
# ---------------------------------------------------------------------------
async def advance(session: AsyncSession, alert: Alert) -> None:
    """Ask the model for the next question or the decision (one loop iteration)."""
    s = get_settings()
    lang = await _lang(session, alert.user_id)
    asked = len(alert.questions)
    elapsed = (clock.now() - clock.aware(alert.time)).total_seconds()

    if elapsed >= s.max_check_in_seconds or alert.step_count >= s.max_steps:
        return await _finalize_limit(session, alert, lang)

    facts = await tools.build_facts(session, alert, lang, questions_left=s.max_questions - asked)
    alert.step_count += 1
    reply = await get_model().next(facts)
    _log_model_calls(session, alert, asked + 1, reply)

    if reply.kind == "question" and not (reply.key or reply.text):
        reply = None  # malformed reply -> treat as a limit
    if reply is None or (reply.kind == "question" and asked >= s.max_questions):
        return await _finalize_limit(session, alert, lang)

    if reply.kind == "question":
        if asked >= s.max_questions:
            return await _finalize_limit(session, alert, lang)
        alert.step_count += 1
        tools.ask_patient(session, alert, reply.key, reply.text, reply.choices, lang)
        alert.state = AlertState.asking
        alert.deadline_at = min(clock.now() + timedelta(seconds=s.answer_timeout_seconds),
                                clock.aware(alert.time) + timedelta(seconds=s.max_check_in_seconds))
        alert.patient_message = None
        alert.speaking_since, alert.paused_remaining_ms = None, None
        await session.flush()
        return

    await _finalize(session, alert, lang, reply.outcome, uncertain=reply.uncertain, reason=reply.reason,
                    stop_reason=StopReason.decided)


async def patient_sos(session: AsyncSession, patient: User, reading: Reading) -> Alert:
    """Emergency button ("Emergency 15"): skip the questions and start the emergency flow.
    The 10 s cancel window still applies, so a mis-tap can be undone."""
    lang = await _lang(session, patient.user_id)
    reason = "Patient pressed the emergency button."
    await lock_patient(session, patient.user_id)
    alert = await active_alert_for(session, patient.user_id)
    if alert is not None:
        alert = await load_alert(session, alert.alert_id, lock=True)
    if alert is None:
        alert = Alert(user_id=patient.user_id, trigger_reading_id=reading.reading_id, trigger_source="sos",
                      state=AlertState.asking, time=clock.now(), latitude=reading.latitude, longitude=reading.longitude)
        session.add(alert)
        await session.flush()
        alert = await load_alert(session, alert.alert_id)
    if alert.state == AlertState.asking:
        await _finalize(session, alert, lang, Outcome.emergency, uncertain=False, reason=reason,
                        stop_reason=StopReason.decided)
    elif alert.state == AlertState.awaiting_approval:
        await _discard_pending(session, alert)
        alert.reason = reason
        await _begin_emergency(session, alert, lang)
    elif alert.state == AlertState.awaiting_caregiver:  # caregivers already alerted: only the call is added
        alert.reason = ((alert.reason or "") + " " + reason).strip()
        await _begin_emergency(session, alert, lang, escalated=True)
    # cancel_window / calling: already an emergency, nothing to add
    await session.commit()
    return alert


def _log_model_calls(session: AsyncSession, alert: Alert, step: int, reply) -> None:
    """Audit every model call (inputs, output, validity, latency)."""
    for i, c in enumerate(reply.calls):
        last = i == len(reply.calls) - 1
        session.add(ModelCall(
            alert_id=alert.alert_id, step=step, attempt=c.get("attempt", i + 1), provider=c["provider"], model=c["model"],
            request=json.dumps(c.get("request"), ensure_ascii=False, default=str) if c.get("request") is not None else None,
            response=json.dumps(c.get("response"), ensure_ascii=False, default=str) if c.get("response") is not None else None,
            kind=reply.kind if (last and c.get("valid")) else None, valid=bool(c.get("valid")), error=c.get("error"),
            latency_ms=c.get("latency_ms"), input_tokens=c.get("input_tokens"), output_tokens=c.get("output_tokens"),
            stop_reason=c.get("stop_reason"), served_model=c.get("served_model"), created_at=clock.now()))
    alert.step_count += max(0, len(reply.calls) - 1)  # retries count towards the 20-step limit


def _has_pending_question(alert: Alert) -> bool:
    return any(q.answer is None for q in alert.questions)


def _pending(alert: Alert):
    return next((q for q in alert.questions if q.answer is None), None)


def resolve_answer(raw: str, source: str, confidence: float | None, choices: list[dict]) -> str:
    """What gets stored as the answer. Emergency words always win (checked on the raw text); a spoken answer that is
    unclear (low confidence, no clear choice, a negated reassurance) becomes "not_sure" - never reassurance."""
    raw = " ".join(raw.split())[:500]
    if source == "tap" or guardrails.is_emergency_answer(raw):
        return raw
    if source == "voice" and confidence is not None and confidence < get_settings().voice_min_confidence:
        return "not_sure"
    mapped = voice.match_choice(raw, choices)
    if mapped:
        return mapped
    return "not_sure" if source == "voice" else raw  # typed free text is kept for the model to read


def _end_pause(alert: Alert, now) -> None:
    """Stop a speaking pause: count the time used (capped) and restart the countdown where it was."""
    if alert.speaking_since is None:
        return
    budget_ms = get_settings().speech_pause_max_seconds * 1000 - (alert.speech_pause_used_ms or 0)
    used = int((now - clock.aware(alert.speaking_since)).total_seconds() * 1000)
    alert.speech_pause_used_ms = (alert.speech_pause_used_ms or 0) + max(0, min(used, budget_ms))
    if alert.state == AlertState.asking and alert.paused_remaining_ms is not None:
        resume = alert.paused_remaining_ms - max(0, used - budget_ms)  # time spoken beyond the budget was not paused
        alert.deadline_at = now + timedelta(milliseconds=max(0, resume))
    alert.speaking_since, alert.paused_remaining_ms = None, None


async def set_speaking(session: AsyncSession, alert: Alert, active: bool) -> Alert:
    """Phase 2: the 15 s no-answer countdown pauses ONLY while the patient is speaking (incl. the short
    tap-to-correct window), at most speech_pause_max_seconds per check-in. The deadline set here already includes
    the whole remaining budget, so if the app never says "stopped", the countdown still fires at the cap."""
    now = clock.now()
    if alert.state != AlertState.asking or not _has_pending_question(alert):
        raise ValueError("there is no question to answer")
    if active and alert.speaking_since is None:
        budget_ms = get_settings().speech_pause_max_seconds * 1000 - (alert.speech_pause_used_ms or 0)
        if budget_ms > 0 and alert.deadline_at is not None:
            remaining = max(0, int((clock.aware(alert.deadline_at) - now).total_seconds() * 1000))
            alert.speaking_since, alert.paused_remaining_ms = now, remaining
            alert.deadline_at = now + timedelta(milliseconds=remaining + budget_ms)
    elif not active:
        _end_pause(alert, now)
    await session.commit()
    return alert


async def submit_answer(session: AsyncSession, alert: Alert, qa_id: int, answer: str,
                        source: str = "tap", confidence: float | None = None) -> Alert:
    if alert.state != AlertState.asking:
        raise ValueError("this check-in is not waiting for an answer")
    qa = _pending(alert)
    if qa is None or qa.qa_id != qa_id:
        raise ValueError("that question is not the current one")
    _end_pause(alert, clock.now())
    qa.answer = resolve_answer(answer, source, confidence, json.loads(qa.choices or "[]"))
    qa.answer_source, qa.confidence = source, confidence
    qa.transcript = " ".join(answer.split())[:500] if source == "voice" else None
    qa.answered_at = clock.now()
    lang = await _lang(session, alert.user_id)
    # FR2: "I cannot breathe / need help" stops the questions immediately -> emergency
    if guardrails.is_emergency_answer(qa.answer):
        await _finalize(session, alert, lang, Outcome.emergency, uncertain=False,
                        reason="Patient reported they cannot breathe / cannot speak / need help.",
                        stop_reason=StopReason.decided)
    else:
        await advance(session, alert)
    await session.commit()
    return alert


async def stop_by_patient(session: AsyncSession, alert: Alert) -> Alert:
    """Stop button (e.g. doing sport): ends the check-in as a false alarm. Only while asking."""
    if alert.state != AlertState.asking:
        raise ValueError("Stop is only possible while the assistant is asking questions")
    lang = await _lang(session, alert.user_id)
    alert.outcome, alert.stop_reason = Outcome.false_alarm, StopReason.patient_stopped
    alert.reason = "Stopped by the patient."
    alert.patient_message = i18n.t("stopped", lang)
    _close(alert)
    await session.commit()
    return alert


def _close(alert: Alert):
    alert.state, alert.deadline_at, alert.closed_at = AlertState.closed, None, clock.now()


# ---------------------------------------------------------------------------
# decisions
# ---------------------------------------------------------------------------
async def _finalize_limit(session, alert: Alert, lang: str):
    """Limits reached (5 questions / 20 steps / 90 s): take the cautious outcome."""
    await _finalize(session, alert, lang, Outcome.notify_caregiver, uncertain=True,
                    reason="Check-in limit reached before a clear decision.", stop_reason=StopReason.limit,
                    message_prefix=i18n.t("limit", lang))


async def _finalize(session: AsyncSession, alert: Alert, lang: str, proposed: Outcome, *, uncertain: bool,
                    reason: str, stop_reason: StopReason, unanswered: bool = False, message_prefix: str = ""):
    s = get_settings()
    v = guardrails.enforce(
        proposed, uncertain=uncertain, reason=reason, answers=[q.answer for q in alert.questions],
        latest_spo2=alert.trigger_reading.oxygen, spo2_low=s.spo2_low, unanswered=unanswered)
    alert.outcome, alert.stop_reason, alert.uncertain, alert.reason = v.outcome, stop_reason, v.uncertain, v.reason
    alert.deadline_at = None
    out = v.outcome

    if out == Outcome.false_alarm:
        alert.patient_message = i18n.t("false_alarm", lang)
        _close(alert)
    elif out == Outcome.need_doctor:
        alert.patient_message = i18n.t("need_doctor", lang)
        _close(alert)
    elif out == Outcome.notify_caregiver:
        act = Action(alert_id=alert.alert_id, tool=Tool.send_caregiver_alert, status=ActionStatus.pending, time=clock.now())
        session.add(act)
        alert.actions.append(act)
        alert.state = AlertState.awaiting_approval  # live Yes / No
        alert.deadline_at = clock.now() + timedelta(seconds=s.approval_timeout_seconds)
        extra = [message_prefix] if message_prefix else ([i18n.t("unsure", lang)] if v.uncertain else [])
        alert.patient_message = _msg(alert, "ask_caregiver", lang, *extra)
    else:
        await _begin_emergency(session, alert, lang, unanswered=unanswered)
    await session.flush()


async def _begin_emergency(session: AsyncSession, alert: Alert, lang: str, *, unanswered=False, escalated=False):
    """Emergency: place_call (consent given at setup) + caregiver alert, after a 10 s cancel window."""
    s = get_settings()
    setting = await session.get(PatientSetting, alert.user_id)
    has_caregivers = bool(await links.accepted_caregivers(session, alert.user_id))  # accepted links only
    consent = bool(setting and setting.call_consent)
    wants: list[Tool] = []
    if consent:
        wants.append(Tool.place_call)
    # In an escalation the caregivers were already alerted and the call is the next step - do not alert them twice.
    # Without call consent there is no call: the only escalation left is an EMERGENCY-priority alert to the caregivers.
    if has_caregivers and (not escalated or not consent):
        wants.append(Tool.send_caregiver_alert)
    alert.outcome = Outcome.emergency
    alert.escalated = alert.escalated or escalated
    prefix = i18n.t("no_answer", lang) if unanswered else ""
    if not wants:
        alert.patient_message = i18n.t("no_setup", lang)
        _close(alert)
        return
    for tool in wants:
        act = Action(alert_id=alert.alert_id, tool=tool, status=ActionStatus.pending, time=clock.now())
        session.add(act)
        alert.actions.append(act)
    alert.state = AlertState.cancel_window
    alert.deadline_at = clock.now() + timedelta(seconds=s.cancel_window_seconds)
    alert.patient_message = _msg(alert, "emergency_cancel", lang, prefix)


# ---------------------------------------------------------------------------
# approvals / cancel
# ---------------------------------------------------------------------------
def _pending_actions(alert: Alert) -> list[Action]:
    return [a for a in alert.actions if a.status == ActionStatus.pending and a.approval is None]


async def answer_caregiver_approval(session: AsyncSession, alert: Alert, yes: bool) -> Alert:
    if alert.state != AlertState.awaiting_approval:
        raise ValueError("no caregiver alert is waiting for approval")
    lang = await _lang(session, alert.user_id)
    action = next(a for a in _pending_actions(alert) if a.tool == Tool.send_caregiver_alert)
    if not yes:
        await gate.record(session, action, ApprovalMethod.live_yes_no, ApprovalDecision.no)
        alert.patient_message = i18n.t("declined", lang)
        _close(alert)
    else:
        await gate.record(session, action, ApprovalMethod.live_yes_no, ApprovalDecision.yes)
        await _send_alert_action(session, alert, action, lang, emergency=False)
    await session.commit()
    return alert


async def _send_alert_action(session, alert: Alert, action: Action, lang: str, *, emergency: bool):
    s = get_settings()
    sent = await tools.send_caregiver_alert(session, alert, action, emergency=emergency)
    if emergency:
        return sent
    if not emergency:
        if sent == 0:  # nobody could be notified -> cannot wait for a confirmation, escalate
            alert.reason = (alert.reason or "") + " Notification could not be sent."
            return await _begin_emergency(session, alert, lang, escalated=True)
        alert.state = AlertState.awaiting_caregiver
        alert.deadline_at = clock.now() + timedelta(seconds=s.caregiver_confirm_seconds)
        alert.patient_message = i18n.t("waiting_caregiver", lang)


async def cancel_emergency(session: AsyncSession, alert: Alert) -> Alert:
    """FR7 / System Design: the patient can cancel during the 10 s window. Logged as false alarm."""
    if alert.state != AlertState.cancel_window:
        raise ValueError("there is nothing to cancel")
    lang = await _lang(session, alert.user_id)
    for act in _pending_actions(alert):
        await gate.record(session, act, ApprovalMethod.setup_consent_cancel_window, ApprovalDecision.cancelled)
    alert.outcome, alert.reason = Outcome.false_alarm, "Emergency cancelled by the patient within the cancel window."
    alert.patient_message = i18n.t("cancelled", lang)
    _close(alert)
    await session.commit()
    return alert


async def _run_emergency_actions(session: AsyncSession, alert: Alert, lang: str):
    """Cancel window ended: the setup consent now counts as the approval."""
    s = get_settings()
    for act in _pending_actions(alert):
        await gate.record(session, act, ApprovalMethod.setup_consent_cancel_window, ApprovalDecision.yes)
    notified = 0
    for act in alert.actions:
        if act.tool == Tool.send_caregiver_alert and act.status == ActionStatus.pending and act.approval is not None:
            notified += await _send_alert_action(session, alert, act, lang, emergency=True) or 0
    call = next((a for a in alert.actions if a.tool == Tool.place_call and a.status == ActionStatus.pending), None)
    if call is None:  # no call consent: the caregivers' in-app alert is all there is - say so plainly
        alert.patient_message = i18n.t("emergency_no_call" if notified else "no_one_reached", lang)
        _close(alert)
        return
    alert.state = AlertState.calling
    alert.patient_message = i18n.t("calling", lang)
    await _try_call(session, alert, call, lang)


async def _try_call(session, alert: Alert, call: Action, lang: str):
    s = get_settings()
    ok = await tools.place_call(session, alert, call)
    if ok:
        alert.patient_message = i18n.t("call_placed", lang)
        _close(alert)
    elif call.attempts >= s.call_max_tries:
        call.status = ActionStatus.failed
        call.next_attempt_at = None
        await _call_failed_fallback(session, alert)  # NFR2: tell every caregiver the call failed
        alert.patient_message = i18n.t("call_failed", lang)
        _close(alert)
    else:
        alert.deadline_at = call.next_attempt_at


async def _call_failed_fallback(session, alert: Alert):
    """NFR2: the emergency call failed after every try -> high-priority in-app notification to all caregivers."""
    await notify.notify_call_failed(session, alert)


# ---------------------------------------------------------------------------
# caregiver feedback (delivery != seen != acknowledged)
# ---------------------------------------------------------------------------
def refresh_status(action: Action):
    """Action status = the best state CONFIRMED by a caregiver's app (never assumed)."""
    if action.tool != Tool.send_caregiver_alert or action.status in (
            ActionStatus.pending, ActionStatus.declined, ActionStatus.cancelled):
        return
    kinds = {r.kind for r in action.replies}
    if ReplyKind.acknowledged in kinds:
        action.status = ActionStatus.acknowledged
    elif ReplyKind.seen in kinds:
        action.status = ActionStatus.seen
    elif any(n.delivered_at for n in action.notifications):
        action.status = ActionStatus.delivered
    elif action.notifications:
        action.status = ActionStatus.sent


async def caregiver_event(session: AsyncSession, action: Action, caregiver_id: int, kind: ReplyKind) -> None:
    alert = await load_alert(session, action.alert_id, lock=True)  # the scheduler may be escalating it right now
    if kind == ReplyKind.seen and any(r.caregiver_id == caregiver_id for r in action.replies):
        return
    if kind in (ReplyKind.acknowledged, ReplyKind.on_my_way) and any(
            r.caregiver_id == caregiver_id and r.kind == kind for r in action.replies):
        return
    reply = CaregiverReply(action_id=action.action_id, caregiver_id=caregiver_id, time=clock.now(), kind=kind)
    session.add(reply)
    action.replies.append(reply)
    await notify.mark(session, caregiver_id, action.alert_id, seen=True,
                      acknowledged=kind in (ReplyKind.acknowledged, ReplyKind.on_my_way))
    refresh_status(action)
    if kind == ReplyKind.acknowledged and alert.state == AlertState.awaiting_caregiver:
        lang = await _lang(session, alert.user_id)
        alert.patient_message = i18n.t("caregiver_confirmed", lang)
        _close(alert)
    await session.commit()


# ---------------------------------------------------------------------------
# the clock: handles whatever deadline is due
# ---------------------------------------------------------------------------
async def tick(session: AsyncSession) -> int:
    now = clock.now()
    handled = 0

    ids = (await session.execute(select(Alert.alert_id).where(
        Alert.state != AlertState.closed, Alert.deadline_at.is_not(None)))).scalars().all()
    for aid in ids:
        try:
            handled += await _tick_one(session, aid, now)
            await session.commit()
        except Exception:  # one broken alert must never stop the deadlines of all the others
            await session.rollback()
            log.exception("scheduler: alert %s failed", aid)
    return handled


async def _tick_one(session: AsyncSession, aid: int, now) -> int:
    s = get_settings()
    # skip_locked: if another worker / request holds this alert, it is being handled - try again next second
    alert = await load_alert(session, aid, lock=True, skip_locked=True)
    if alert is None or alert.state == AlertState.closed or alert.deadline_at is None:
        return 0
    if clock.aware(alert.deadline_at) > now:
        return 0
    lang = await _lang(session, alert.user_id)
    st = alert.state
    if st == AlertState.asking:
        elapsed = (now - clock.aware(alert.time)).total_seconds()
        if elapsed >= s.max_check_in_seconds and not _has_pending_question(alert):
            await _finalize_limit(session, alert, lang)
        else:  # FR3: no answer in 15 s during an alert -> emergency
            await _finalize(session, alert, lang, Outcome.emergency, uncertain=False,
                            reason="No answer within the time limit.", stop_reason=StopReason.no_answer,
                            unanswered=True)
    elif st == AlertState.awaiting_approval:
        # a patient who cannot answer Yes/No is treated like "no answer": escalate
        await _discard_pending(session, alert)
        await _begin_emergency(session, alert, lang, unanswered=True)
        alert.stop_reason = StopReason.no_answer
    elif st == AlertState.cancel_window:
        await _run_emergency_actions(session, alert, lang)
    elif st == AlertState.awaiting_caregiver:
        # nobody confirmed in 2 minutes -> automatic call to 15 (agreed at setup)
        alert.reason = (alert.reason or "") + " No caregiver confirmed in time."
        await _begin_emergency(session, alert, lang, escalated=True)
    elif st == AlertState.calling:
        call = next((a for a in alert.actions if a.tool == Tool.place_call and a.status == ActionStatus.pending), None)
        if call:
            await _try_call(session, alert, call, lang)
    return 1


async def _discard_pending(session, alert: Alert):
    """Pending live-approval actions that were never answered are recorded as 'no' so the
    audit trail stays complete (every action has exactly one approval)."""
    for act in _pending_actions(alert):
        await gate.record(session, act, ApprovalMethod.live_yes_no, ApprovalDecision.no)
