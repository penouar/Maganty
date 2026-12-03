"""The six tools from the System Design. Four only read/ask (can be undone); two
(send_caregiver_alert, place_call) cannot be undone and refuse to run without approval."""
import json
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import baseline, clock, i18n, reminders
from ..config import get_settings
from ..models import (
    Action, ActionStatus, Alert, AlertState, CaregiverLink, MedicalPlan,
    PatientSetting, QuestionAnswer, Reading, Tool, User,
)
from .. import notify
from ..providers import get_provider
from .gate import require_yes
from ..rules import reading_reason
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


def time_of_day(now, tz=None) -> str:
    try:
        if tz is None:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo(get_settings().timezone)
        hour = now.astimezone(tz).hour
    except Exception:  # no tz database: fall back to UTC
        hour = now.hour
    return "night" if hour < 6 else "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"


async def build_facts(session: AsyncSession, alert: Alert, lang: str, questions_left: int) -> Facts:
    """Minimum data for the model (System Design): no name, phone or exact location."""
    s = get_settings()
    readings = await get_readings(session, alert.user_id)
    alerts = await get_recent_alerts(session, alert.user_id, alert.alert_id)
    plan = await get_medical_plan(session, alert.user_id)
    base = await baseline.personal_baseline(session, alert.user_id)
    now = clock.now()
    trig = alert.trigger_reading
    trend = None
    if base:
        trend = {"heart_rate_vs_baseline": trig.heart_rate - base["heart_rate"],
                 "oxygen_vs_baseline": trig.oxygen - base["oxygen"]}
    elapsed = (now - clock.aware(alert.time)).total_seconds()
    return Facts(
        trigger={"heart_rate": trig.heart_rate, "oxygen": trig.oxygen, "source": alert.trigger_source,
                 "reason": reading_reason(trig.heart_rate, trig.oxygen, s)},
        recent_readings=[{"heart_rate": r.heart_rate, "oxygen": r.oxygen,
                          "seconds_ago": int((now - clock.aware(r.time)).total_seconds())} for r in readings],
        recent_alerts=[{"outcome": a.outcome.value, "hours_ago": round((now - clock.aware(a.time)).total_seconds() / 3600, 1)}
                       for a in alerts],
        medical_plan=[{"type": p.item_type.value, "item": " ".join(x for x in (p.item, p.dose) if x),
                       **({"times": reminders.parse_times(p.times)} if p.times else {})} for p in plan],
        qa=[QA(q.key, q.question, q.answer) for q in alert.questions],
        language=lang,
        questions_left=questions_left,
        baseline=base,
        trend=trend,
        time_of_day=time_of_day(now, await reminders.tz_for(session, alert.user_id)),
        medicine_taken_today=await reminders.medicine_taken_today(session, alert.user_id, now),  # phase F
        appointment_attended=await reminders.appointment_attended(session, alert.user_id, now),  # phase F
        seconds_left=max(0, int(s.max_check_in_seconds - elapsed)),
        seed=alert.alert_id,
        patient_seed=alert.user_id,
    )


# ---------- irreversible tools (behind the gate) ------------------------------
def _maps_link(lat, lon) -> str:
    return f"https://maps.google.com/?q={lat},{lon}"


async def send_caregiver_alert(session: AsyncSession, alert: Alert, action: Action, *, emergency: bool) -> int:
    """In-app notification to ALL caregivers (phase 1: no SMS). Returns how many were notified.
    'sent' only means it is in their inbox: delivery is confirmed later by their app."""
    require_yes(action)
    assert action.tool == Tool.send_caregiver_alert
    sent = await notify.notify_alert(session, alert, action, emergency=emergency)
    action.attempts += 1
    action.status = ActionStatus.sent if sent else ActionStatus.failed
    await session.flush()
    return sent


def call_message(patient: User, alert: Alert, setting: PatientSetting | None) -> str:
    r = alert.trigger_reading
    msg = (f"Automatic medical alert from Maganty. Patient {patient.name} may be having a cardiac emergency. "
           f"Heart rate {r.heart_rate}, oxygen {r.oxygen} percent.")
    if setting and setting.share_location and alert.latitude is not None:
        msg += f" Location latitude {alert.latitude:.5f}, longitude {alert.longitude:.5f}."
    if setting and setting.emergency_contact_phone:  # phase F: the separate emergency contact
        msg += f" Emergency contact: {setting.emergency_contact_name or 'not named'}, {setting.emergency_contact_phone}."
    return msg + " This is an automated message."


async def place_call(session: AsyncSession, alert: Alert, action: Action) -> bool:
    """One call attempt. Returns True if the provider accepted the call."""
    require_yes(action)
    assert action.tool == Tool.place_call
    s = get_settings()
    setting = await session.get(PatientSetting, alert.user_id)
    target = setting.emergency_number if setting else "15"
    res = await get_provider().place_call(target, call_message(alert.patient, alert, setting))  # always simulated
    action.attempts += 1
    log = json.loads(action.detail or "[]")
    log.append({"attempt": action.attempts, "to": target, "ok": res.ok, "sid": res.sid, "error": res.error,
                "simulated": True, "at": clock.now().isoformat()})
    action.detail = json.dumps(log)
    if res.ok:
        action.status = ActionStatus.sent
    else:
        action.next_attempt_at = clock.now() + timedelta(seconds=s.call_retry_seconds)
    await session.flush()
    return res.ok
