"""The six tools from the System Design. Four only read/ask (can be undone); two
(send_caregiver_alert, place_call) cannot be undone and refuse to run without approval."""
import json
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import clock, i18n
from ..config import get_settings
from ..models import (
    Action, ActionStatus, Alert, AlertState, CaregiverLink, MedicalPlan, Notification,
    PatientSetting, QuestionAnswer, Reading, Tool, User,
)
from ..providers import SimulatedProvider, TwilioProvider, get_provider, resolve_call_target
from ..security import make_link_token
from .gate import require_yes
from .model_interface import Facts, QA


# ---------- read-only tools -------------------------------------------------
async def get_readings(session: AsyncSession, user_id: int, n: int = 5) -> list[Reading]:
    rows = (await session.execute(
        select(Reading).where(Reading.user_id == user_id).order_by(Reading.time.desc()).limit(n))).scalars().all()
    return list(reversed(rows))


async def get_recent_alerts(session: AsyncSession, user_id: int, exclude_alert_id: int | None = None, n: int = 5):
    q = select(Alert).where(Alert.user_id == user_id, Alert.outcome.is_not(None)).order_by(Alert.time.desc()).limit(n + 1)
    rows = [a for a in (await session.execute(q)).scalars().all() if a.alert_id != exclude_alert_id][:n]
    return rows


async def get_medical_plan(session: AsyncSession, user_id: int) -> list[MedicalPlan]:
    return list((await session.execute(select(MedicalPlan).where(MedicalPlan.user_id == user_id))).scalars().all())


def ask_patient(session: AsyncSession, alert: Alert, key: str | None, text: str | None,
                choices: list[dict] | None, lang: str) -> QuestionAnswer:
    """Shows one short question to the patient (the app polls /alerts/active). The answer
    comes back through POST /alerts/{id}/answer."""
    if key:
        text, choices = i18n.question_text(key, lang), i18n.question_choices(key, lang)
    qa = QuestionAnswer(alert_id=alert.alert_id, question=(text or "")[:500], key=key or "free",
                        choices=json.dumps(choices or [], ensure_ascii=False), asked_at=clock.now())
    session.add(qa)
    alert.questions.append(qa)
    return qa


async def build_facts(session: AsyncSession, alert: Alert, lang: str, questions_left: int) -> Facts:
    s = get_settings()
    readings = await get_readings(session, alert.user_id)
    alerts = await get_recent_alerts(session, alert.user_id, alert.alert_id)
    plan = await get_medical_plan(session, alert.user_id)
    now = clock.now()
    trig = alert.trigger_reading
    return Facts(
        trigger={"heart_rate": trig.heart_rate if trig else None, "oxygen": trig.oxygen if trig else None,
                 "source": alert.trigger_source},
        recent_readings=[{"heart_rate": r.heart_rate, "oxygen": r.oxygen,
                          "seconds_ago": int((now - clock.aware(r.time)).total_seconds())} for r in readings],
        recent_alerts=[{"outcome": a.outcome.value, "hours_ago": round((now - clock.aware(a.time)).total_seconds() / 3600, 1)}
                       for a in alerts],
        medical_plan=[{"type": p.item_type.value, "item": p.item} for p in plan],
        qa=[QA(q.key, q.question, q.answer) for q in alert.questions],
        language=lang,
        questions_left=questions_left,
    )


# ---------- irreversible tools (behind the gate) ------------------------------
async def _caregivers(session: AsyncSession, patient_id: int) -> list[User]:
    return list((await session.execute(
        select(User).join(CaregiverLink, CaregiverLink.caregiver_id == User.user_id)
        .where(CaregiverLink.patient_id == patient_id))).scalars().all())


def _maps_link(lat, lon) -> str:
    return f"https://maps.google.com/?q={lat},{lon}"


def caregiver_message(patient: User, setting: PatientSetting | None, alert: Alert, plan: list[MedicalPlan],
                      link: str, emergency: bool) -> str:
    r = alert.trigger_reading
    head = "MAGANTY EMERGENCY" if emergency else "MAGANTY alert"
    parts = [f"{head}: {patient.name} may need help.",
             f"Heart rate {r.heart_rate} bpm, oxygen {r.oxygen}%." if r else "No watch reading yet."]
    answers = [q for q in alert.questions if q.answer]
    if answers:
        parts.append("Reported: " + "; ".join(f"{q.key}={q.answer}" for q in answers if q.key != "free") + ".")
    if alert.uncertain:
        parts.append("The system is not sure what is happening.")
    if setting and setting.share_medical_context and plan:
        parts.append("Medical context: " + ", ".join(p.item for p in plan[:4]) + ".")
    if setting and setting.share_location and alert.latitude is not None:
        parts.append(f"Location: {_maps_link(alert.latitude, alert.longitude)}")
    parts.append(f"Open: {link}")
    return " ".join(parts)


async def send_caregiver_alert(session: AsyncSession, alert: Alert, action: Action, *, emergency: bool) -> int:
    """Sends the notification to ALL caregivers. Returns how many were sent."""
    require_yes(action)
    assert action.tool == Tool.send_caregiver_alert
    provider = get_provider()
    patient = alert.patient
    setting = await session.get(PatientSetting, alert.user_id)
    plan = await get_medical_plan(session, alert.user_id)
    sent = 0
    for cg in await _caregivers(session, alert.user_id):
        token = make_link_token(cg.user_id, action.action_id)
        link = f"{get_settings().public_base_url}/ui/caregiver.html?token={token}"
        res = await provider.send_message(cg.phone, caregiver_message(patient, setting, alert, plan, link, emergency))
        session.add(Notification(action_id=action.action_id, caregiver_id=cg.user_id, provider_sid=res.sid,
                                 status="sent" if res.ok else "failed", sent_at=clock.now()))
        sent += int(res.ok)
    action.attempts += 1
    action.status = ActionStatus.sent if sent else ActionStatus.failed
    await session.flush()
    return sent


def call_message(patient: User, alert: Alert, setting: PatientSetting | None) -> str:
    r = alert.trigger_reading
    msg = (f"Automatic medical alert from Maganty. Patient {patient.name} may be having a cardiac emergency. "
           + (f"Heart rate {r.heart_rate}, oxygen {r.oxygen} percent." if r else "No watch reading is available."))
    if setting and setting.share_location and alert.latitude is not None:
        msg += f" Location latitude {alert.latitude:.5f}, longitude {alert.longitude:.5f}."
    return msg + " This is an automated message."


async def place_call(session: AsyncSession, alert: Alert, action: Action) -> bool:
    """One call attempt. Returns True if the provider accepted the call."""
    require_yes(action)
    assert action.tool == Tool.place_call
    s = get_settings()
    setting = await session.get(PatientSetting, alert.user_id)
    target, real = resolve_call_target(setting.emergency_number if setting else "15", s)
    provider = get_provider()
    if isinstance(provider, TwilioProvider) and not s.emergency_demo_number and not s.allow_real_emergency_calls:
        provider = SimulatedProvider(s)  # safety switch: never dial the real emergency number by accident
    res = await provider.place_call(target, call_message(alert.patient, alert, setting))
    action.attempts += 1
    log = json.loads(action.detail or "[]")
    log.append({"attempt": action.attempts, "to": target, "ok": res.ok, "sid": res.sid, "error": res.error,
                "real_emergency_number": real, "at": clock.now().isoformat()})
    action.detail = json.dumps(log)
    if res.ok:
        action.status = ActionStatus.sent
    else:
        action.next_attempt_at = clock.now() + timedelta(seconds=s.call_retry_seconds)
    await session.flush()
    return res.ok
