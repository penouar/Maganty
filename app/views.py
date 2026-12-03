"""Serialisers: what the patient app and the caregiver app are allowed to see."""
import json
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import clock, i18n, links, notify, reminders
from .agent import orchestrator as orch
from .config import get_settings
from .models import (
    Action, ActionStatus, Alert, AlertState, CaregiverLink, DoctorLink, MedicalPlan, MonitoringPause, Notification, Outcome,
    PatientSetting, Reading, Tool, User,
)
from .rules import is_abnormal_value

# Honest wording: never imply help arrived without confirmation (PRD "Show what happened")
STATUS_LABEL = {
    ActionStatus.pending: "Waiting",
    ActionStatus.sent: "Sent (delivery not confirmed)",
    ActionStatus.delivered: "Delivered (not yet seen)",
    ActionStatus.seen: "Seen (not yet acknowledged)",
    ActionStatus.acknowledged: "Acknowledged by a caregiver",
    ActionStatus.declined: "Declined",
    ActionStatus.cancelled: "Cancelled",
    ActionStatus.failed: "Failed",
}


def action_view(a: Action, lang: str = "en", names: dict | None = None) -> dict:
    key = a.status.value
    if a.tool == Tool.place_call and key in ("sent", "failed"):
        key = "call_" + key
    label = i18n.action_label(key, lang)
    return {"action_id": a.action_id, "tool": a.tool.value, "status": a.status.value, "label": label,
            "attempts": a.attempts,
            "approval": (a.approval.decision.value if a.approval else None),
            "caregivers_notified": len(a.notifications),
            # per caregiver, only what their app confirmed (PRD: never imply someone saw it)
            "recipients": [{"name": (names or {}).get(n.user_id, ""), "status": notify.recipient_status(n)}
                           for n in sorted(a.notifications, key=lambda n: n.user_id)], "acknowledged_by": len([r for r in a.replies if r.kind.value == "acknowledged"])}


def reading_view(r: Reading | None) -> dict | None:
    return None if r is None else {"heart_rate": r.heart_rate, "oxygen": r.oxygen, "time": clock.aware(r.time).isoformat(),
                                    "latitude": r.latitude, "longitude": r.longitude}


def _color(alert: Alert | None, abnormal: bool) -> str:
    if alert is None:
        return "orange" if abnormal else "green"
    if alert.outcome == Outcome.emergency or alert.state in (AlertState.cancel_window, AlertState.calling):
        return "red"
    if alert.state == AlertState.closed and alert.outcome == Outcome.false_alarm:
        return "green"
    return "orange"


async def patient_state(session: AsyncSession, user: User) -> dict:
    s = get_settings()
    now = clock.now()
    setting = await session.get(PatientSetting, user.user_id)
    lang = setting.language if setting else "darija"
    latest = (await session.execute(select(Reading).where(Reading.user_id == user.user_id)
                                    .order_by(Reading.time.desc()).limit(1))).scalar_one_or_none()
    abnormal = bool(latest) and is_abnormal_value(latest.heart_rate, latest.oxygen, s) and (
        now - clock.aware(latest.time) < timedelta(minutes=2))

    alert = await orch.active_alert_for(session, user.user_id)
    if alert is None:  # show the last result for 10 minutes so the patient can read what happened
        last = (await session.execute(orch._alert_query().where(Alert.user_id == user.user_id)
                                      .order_by(Alert.alert_id.desc()).limit(1))).scalar_one_or_none()
        if last and now - clock.aware(last.closed_at or last.time) < timedelta(minutes=10):
            alert = last

    accepted = await links.accepted_caregivers(session, user.user_id)
    caregivers = [c for c, _ in accepted]
    # names of everyone who was ever notified (a caregiver removed since still appears in this alert's status)
    names = {u.user_id: u.name for u in (await session.execute(select(User).join(
        Notification, Notification.user_id == User.user_id).where(Notification.alert_id == (alert.alert_id if alert else -1)))).scalars()}
    names.update({c.user_id: c.name for c in caregivers})
    pending_doctors = (await session.execute(select(DoctorLink).where(
        DoctorLink.patient_id == user.user_id, DoctorLink.status == links.PENDING))).scalars().all()
    out = {"language": lang, "color": _color(alert, abnormal), "latest_reading": reading_view(latest),
           "patient_name": user.name, "caregivers": [c.name for c in caregivers],
           "paused": await session.get(MonitoringPause, user.user_id) is not None,
           "idle_message": i18n.t("idle_careful" if abnormal else "idle_ok", lang), "alert": None,
           "max_questions": s.max_questions,
           # warnings on the home screen: no emergency call allowed / nobody to alert
           "call_consent": bool(setting and setting.call_consent), "onboarded": user.onboarded_at is not None,
           # phase C: who will be alerted (accepted only, priority order) and whether we last saw them reachable
           "caregiver_status": [{"name": c.name, "relationship": l.relationship_label, **links.reachability(c)}
                                for c, l in accepted],
           "doctor_requests": len(pending_doctors),
           # phase F: reminders due now, and "measuring again" after an implausible value
           "reminders": await reminders.active(session, user.user_id, now),
           "remeasure": bool(latest and latest.implausible and now - clock.aware(latest.time) < timedelta(seconds=s.remeasure_window_seconds))}
    if alert:
        q = orch._pending(alert)
        answered = [x for x in alert.questions if x.answer is not None]
        out["alert"] = {
            "alert_id": alert.alert_id, "state": alert.state.value, "outcome": alert.outcome.value if alert.outcome else None,
            "trigger_source": alert.trigger_source,
            "acknowledged_by": sorted({names.get(r.caregiver_id, "") for a in alert.actions for r in a.replies
                                       if r.kind.value in ("acknowledged", "on_my_way")} - {""}),
            "on_the_way": sorted({names.get(r.caregiver_id, "") for a in alert.actions for r in a.replies
                                  if r.kind.value == "on_my_way"} - {""}),
            "reasons": notify.reason_keys(alert),  # phase F: "why?" on the result screen
            "stop_reason": alert.stop_reason.value if alert.stop_reason else None,
            "uncertain": alert.uncertain, "escalated": alert.escalated, "message": i18n.relocalize(alert.patient_message, lang),
            "seconds_left": (max(0, int((clock.aware(alert.deadline_at) - now).total_seconds()))
                             if alert.deadline_at else None),
            "question": ({"qa_id": q.qa_id,
                          # catalog questions are re-translated so a language change applies mid check-in
                          "text": i18n.question_text(q.key, lang) if i18n.is_catalog(q.key) else q.question,
                          "choices": (i18n.question_choices(q.key, lang) if i18n.is_catalog(q.key)
                                      else json.loads(q.choices or "[]")),
                          "number": len(alert.questions)} if q and alert.state == AlertState.asking else None),
            "answers_recorded": len(answered),
            "speaking": alert.speaking_since is not None,
            "pause_left_seconds": max(0, s.speech_pause_max_seconds - (alert.speech_pause_used_ms or 0) // 1000
                                      - (int((now - clock.aware(alert.speaking_since)).total_seconds())
                                         if alert.speaking_since else 0)),
            "last_answer_recorded": (i18n.t("recorded", lang) if answered and q is not None else None),
            "actions": [action_view(a, lang, names) for a in alert.actions],
        }
    return out


# ------------------------------ caregiver ------------------------------------
def next_step_text(alert: Alert, patient: User) -> str:
    if alert.outcome == Outcome.emergency or alert.escalated:
        return (f"Emergency escalation was started for {patient.name}. Call them now on {patient.phone}; if you can, "
                f"go to them. Do not wait for more information.")
    return (f"Call {patient.name} now on {patient.phone}. If they do not answer, go to them or call 15. "
            f"Then press \"I received this\" so {patient.name} knows someone is responding.")


async def caregiver_alert_view(session: AsyncSession, alert: Alert, caregiver_id: int) -> dict:
    patient = alert.patient
    setting = await session.get(PatientSetting, patient.user_id)
    viewer = await session.get(User, caregiver_id)
    cg_lang = viewer.language if viewer else "en"
    plan = (await session.execute(select(MedicalPlan).where(MedicalPlan.user_id == patient.user_id))).scalars().all()
    r = alert.trigger_reading
    # both the patient's global switch AND this caregiver's own permission must allow it
    link = await links.caregiver_link(session, patient.user_id, caregiver_id)
    share_loc = bool(setting and setting.share_location and link and link.share_location and alert.latitude is not None)
    share_med = bool(setting and setting.share_medical_context and link and link.share_medical_context)
    caregiver_action = next((a for a in alert.actions if a.tool == Tool.send_caregiver_alert), None)
    mine = [a for a in alert.actions if any(n.user_id == caregiver_id for n in a.notifications)]
    my_action = mine[0] if mine else caregiver_action
    return {
        "alert_id": alert.alert_id,
        "patient": {"name": patient.name, "phone": patient.phone},
        "time": clock.aware(alert.time).isoformat(),
        "category": ("Emergency" if (alert.outcome == Outcome.emergency or alert.escalated) else "Needs attention"),
        # preview: category + one-line why, no sensitive detail (usability finding)
        "preview": f"{patient.name}: {'emergency escalation started' if alert.outcome == Outcome.emergency else 'may need assistance'} "
                   f"- {r.heart_rate} bpm, oxygen {r.oxygen}%",
        "readings": {"heart_rate": r.heart_rate, "oxygen": r.oxygen},
        # in the CAREGIVER's language: the question as asked and the answer label (phase E: bank questions)
        "symptoms": [{"question": q.question, "answer": q.answer, "key": q.key, "source": q.answer_source,
                      "transcript": q.transcript,
                      "question_label": i18n.question_text(q.key, cg_lang) if i18n.is_catalog(q.key) else q.question,
                      "answer_label": i18n.answer_label(q.key, q.answer, cg_lang)} for q in alert.questions if q.answer],
        "uncertain": alert.uncertain,
        "why_alerted": alert.reason,
        "stop_reason": alert.stop_reason.value if alert.stop_reason else None,
        "medical_context": ([{"type": p.item_type.value, "item": p.item} for p in plan] if share_med else None),
        "location": ({"latitude": alert.latitude, "longitude": alert.longitude,
                      "map_url": f"https://maps.google.com/?q={alert.latitude},{alert.longitude}"} if share_loc else None),
        "shared": {"location": share_loc, "medical_context": share_med},
        "next_step": next_step_text(alert, patient),
        # phase F: the patient's separate emergency contact (e.g. a neighbour without the app)
        "emergency_contact": ({"name": setting.emergency_contact_name, "phone": setting.emergency_contact_phone}
                              if setting and setting.emergency_contact_phone else None),
        "guidance_status": "pending clinical review",
        "reasons": notify.reason_keys(alert),
        "outcome": alert.outcome.value if alert.outcome else None,
        "trigger_source": alert.trigger_source,
        "escalated": alert.escalated,
        "seconds_left": (max(0, int((clock.aware(alert.deadline_at) - clock.now()).total_seconds()))
                         if alert.deadline_at and alert.state == AlertState.awaiting_caregiver else None),
        "call_status": next((a.status.value for a in alert.actions if a.tool == Tool.place_call), None),
        "state": alert.state.value,
        "status": ({"value": my_action.status.value, "label": STATUS_LABEL[my_action.status],
                    "acknowledged_by_me": any(rp.caregiver_id == caregiver_id and rp.kind.value in ("acknowledged", "on_my_way")
                                              for rp in my_action.replies),
                    "on_my_way_by_me": any(rp.caregiver_id == caregiver_id and rp.kind.value == "on_my_way"
                                           for rp in my_action.replies)} if my_action else None),
        "action_id": my_action.action_id if my_action else None,
    }


async def caregiver_alerts(session: AsyncSession, caregiver_id: int) -> list[Alert]:
    """Alerts this caregiver was notified about, for patients they still follow (accepted link)."""
    ids = (await session.execute(select(Notification.alert_id).join(Alert, Alert.alert_id == Notification.alert_id)
                                 .join(CaregiverLink, (CaregiverLink.patient_id == Alert.user_id)
                                       & (CaregiverLink.caregiver_id == caregiver_id) & (CaregiverLink.status == links.ACCEPTED))
                                 .where(Notification.user_id == caregiver_id).distinct())).scalars().all()
    if not ids:
        return []
    rows = (await session.execute(orch._alert_query().where(Alert.alert_id.in_(ids)).order_by(Alert.alert_id.desc()))).scalars().all()
    return list(rows)


# ------------------------------ history for caregivers (if shared) and doctors ------------------------------
async def closed_history(session: AsyncSession, patient_id: int, limit: int = 30) -> list[dict]:
    """Finished alerts only: doctors (and caregivers the patient shares history with) never see a live alert here."""
    rows = (await session.execute(orch._alert_query().where(Alert.user_id == patient_id, Alert.state == AlertState.closed)
                                  .order_by(Alert.alert_id.desc()).limit(limit))).scalars().all()
    return [{"alert_id": a.alert_id, "time": clock.aware(a.time).isoformat(),
             "closed_at": clock.aware(a.closed_at).isoformat() if a.closed_at else None,
             "trigger_source": a.trigger_source, "outcome": a.outcome.value if a.outcome else None,
             "stop_reason": a.stop_reason.value if a.stop_reason else None, "uncertain": a.uncertain,
             "escalated": a.escalated, "readings": {"heart_rate": a.trigger_reading.heart_rate, "oxygen": a.trigger_reading.oxygen},
             "reasons": notify.reason_keys(a),
             "answers": [{"key": q.key, "question": q.question, "answer": q.answer} for q in a.questions if q.answer]}
            for a in rows]
