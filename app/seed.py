"""Demo data (only when SEED_DEMO_DATA=true and never in production mode).

Aalia: patient, emergency call ON, two caregivers (Samira, Samir), a medical plan, a week of normal readings.
Youssef: patient, emergency call OFF (shows the "no call" warning and behaviour), one caregiver (Samira).
Samira, Samir: caregivers. Dr. Karim: doctor (approved by Aalia, pending for Youssef).
Phase E: ten more patient profiles with different histories (PROFILES below), followed by Samir, so that the rich
mock model visibly asks different people different questions. All data is invented demo data."""
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from . import clock
from .models import (
    AccessLog, Action, Alert, AlertFeedback, AlertState, Appointment, Approval, Reminder, Outcome, StopReason, CaregiverLink, CaregiverReply, DoctorLink, ItemType, MedicalPlan, ModelCall, MonitoringPause, Notification,
    PatientSetting, QuestionAnswer, Reading, Role, User,
)
from .providers import SimulatedProvider
from .security import hash_password, real_now

DEMO_DOMAIN = "@maganty.demo"
DEMO_PASSWORD = "maganty-demo-1"  # demo accounts only; the login page uses one-tap buttons instead

# email, name, role, phone, language, "about" key (translated by the app)
DEMO_ACCOUNTS = [
    ("aalia@maganty.demo", "Aalia", Role.patient, "+212600000001", "darija", "aalia"),
    ("youssef@maganty.demo", "Youssef", Role.patient, "+212600000004", "fr", "youssef"),
    ("samira@maganty.demo", "Samira", Role.caregiver, "+212600000002", "darija", "samira"),
    ("samir@maganty.demo", "Samir", Role.caregiver, "+212600000003", "fr", "samir"),
    ("karim@maganty.demo", "Dr. Karim", Role.doctor, "+212600000005", "fr", "karim"),
]

# Phase E demo patients: (email, name, phone, language, about key, profile). Invented data, for the demo only.
PROFILES = [
    ("hamza@maganty.demo", "Hamza", "+212600000011", "fr", "hamza", dict(
        baseline=(50, 98), meds=[], rules=["Trains for sport 5 days a week"], alerts=[])),
    ("fatima@maganty.demo", "Fatima", "+212600000012", "darija", "fatima", dict(
        baseline=(64, 96), meds=["Bisoprolol 2.5 mg (morning)", "Amlodipine 5 mg (evening)"], rules=["Low-salt diet"],
        alerts=[(6, "need_doctor", "watch", 124, 96)], appointments=[(1, "Cardiology check-up", "CHU Ibn Rochd")])),
    ("nadia@maganty.demo", "Nadia", "+212600000013", "en", "nadia", dict(
        baseline=(76, 98), meds=[], rules=["Limit coffee"],
        alerts=[(1, "false_alarm", "watch", 128, 98), (3, "false_alarm", "manual", 96, 98), (5, "false_alarm", "watch", 125, 97)])),
    ("omar@maganty.demo", "Omar", "+212600000014", "ar", "omar", dict(
        baseline=(70, 96), meds=["Aspirin 75 mg (morning)", "Atorvastatin 20 mg (evening)"], rules=["Avoid heavy effort"],
        alerts=[(2, "emergency", "watch", 145, 95)], appointments=[(3, "Follow-up after the emergency", "Clinique Atlas")])),
    ("khadija@maganty.demo", "Khadija", "+212600000015", "darija", "khadija", dict(
        baseline=(74, 97), meds=["Ramipril 5 mg (morning)", "Metformin 500 mg (evening)"], rules=[], alerts=[],
        doses=[(28, "taken"), (16, "missed"), (2, "missed")])),
    ("rachid@maganty.demo", "Rachid", "+212600000016", "fr", "rachid", dict(
        baseline=(80, 94), meds=["Salbutamol inhaler (when needed)"], rules=["No smoking"],
        alerts=[(4, "notify_caregiver", "watch", 88, 90)])),
    ("salma@maganty.demo", "Salma", "+212600000017", "en", "salma", dict(
        baseline=(72, 98), meds=[], rules=["Poor sleep: no screens late at night"], alerts=[])),
    ("yassine@maganty.demo", "Yassine", "+212600000018", "fr", "yassine", dict(
        baseline=(78, 98), meds=[], rules=["History of palpitations: limit coffee and energy drinks"],
        alerts=[(9, "need_doctor", "manual", 118, 98)])),
    ("leila@maganty.demo", "Leila", "+212600000019", "ar", "leila", dict(
        baseline=(68, 96), meds=["Vitamin D (morning)"], rules=["Walk with a cane"],
        alerts=[(5, "need_doctor", "fall", 92, 96)])),
    ("mehdi@maganty.demo", "Mehdi", "+212600000020", "en", "mehdi", dict(
        baseline=None, meds=[], rules=[], alerts=[])),
]
DEMO_ACCOUNTS += [(e, n, Role.patient, ph, lang, about) for e, n, ph, lang, about, _ in PROFILES]
_PROFILE = {e: prof for e, _, _, _, _, prof in PROFILES}


def is_demo_email(email: str | None) -> bool:
    return bool(email) and email.endswith(DEMO_DOMAIN)


async def _demo_users(session: AsyncSession) -> dict[str, User]:
    emails = [a[0] for a in DEMO_ACCOUNTS]
    return {u.email: u for u in (await session.execute(select(User).where(User.email.in_(emails)))).scalars()}


async def seed_demo(session: AsyncSession) -> None:
    """Create whichever demo account is missing (and its setup). Existing accounts are left as they are."""
    users = await _demo_users(session)
    created = []
    for email, name, role, phone, lang, _ in DEMO_ACCOUNTS:
        if email not in users:
            u = User(name=name, role=role, phone=phone, email=email, language=lang, password_hash=hash_password(DEMO_PASSWORD),
                     terms_accepted_at=real_now(), onboarded_at=real_now())
            session.add(u)
            users[email] = u
            created.append(email)
    if not created:
        return
    await session.flush()
    for email in created:
        _setup(session, users, email)
    await session.commit()


def _setup(session: AsyncSession, users: dict[str, User], email: str) -> None:
    if email == "aalia@maganty.demo":
        _setup_aalia(session, users)
    elif email == "youssef@maganty.demo":
        _setup_youssef(session, users)
    elif email in _PROFILE:
        _setup_profile(session, users, email)


def _setup_profile(session: AsyncSession, u: dict[str, User], email: str) -> None:
    """A phase E demo patient: consent, plan, a week of readings around their usual values, past alerts, Samir."""
    p, prof = u[email], _PROFILE[email]
    session.add(PatientSetting(patient_id=p.user_id, call_consent=True, consent_date=date.today(), consent_answered_at=real_now(),
                               language=p.language, share_location=True, share_medical_context=True, emergency_number="15"))
    if "samir@maganty.demo" in u:
        session.add(_link(p, u["samir@maganty.demo"], "child", 0))
    for m in prof["meds"]:  # "Name 5 mg (morning)" -> item, dose, reminder time
        name, _, rest = m.partition(" ")
        times = ",".join(t for k, t in (("morning", "08:00"), ("evening", "20:00")) if k in m) or None
        session.add(MedicalPlan(user_id=p.user_id, item_type=ItemType.medicine, item=name, dose=rest or None, times=times))
    for when_days, title, place in prof.get("appointments", []):
        session.add(Appointment(user_id=p.user_id, title=title, place=place, at=clock.now() + timedelta(days=when_days)))
    for hours_ago, status in prof.get("doses", []):  # medicine log (adherence)
        session.add(Reminder(user_id=p.user_id, kind="medicine", ref_id=0, title="Ramipril - 5 mg (morning)",
                             due_at=clock.now() - timedelta(hours=hours_ago), status=status, caregivers_notified=True))
    for r in prof["rules"]:
        session.add(MedicalPlan(user_id=p.user_id, item_type=ItemType.restriction, item=r))
    if prof["baseline"]:
        hr0, ox0 = prof["baseline"]
        session.add(Reading(user_id=p.user_id, heart_rate=hr0, oxygen=ox0, time=clock.now() - timedelta(minutes=40)))
        for day in range(1, 8):
            for hour, dh, do in ((8, -2, 0), (14, 4, -1), (21, 0, 0)):
                session.add(Reading(user_id=p.user_id, heart_rate=hr0 + dh + day % 3, oxygen=min(100, ox0 + do),
                                    time=clock.now() - timedelta(days=day, hours=hour)))
    for days_ago, outcome, source, hr, ox in prof["alerts"]:
        when = clock.now() - timedelta(days=days_ago, hours=3)
        r = Reading(user_id=p.user_id, heart_rate=hr, oxygen=ox, time=when)
        session.add(r)
        session.add(Alert(user_id=p.user_id, trigger_reading=r, outcome=Outcome(outcome), stop_reason=StopReason.decided,
                          time=when, closed_at=when + timedelta(minutes=2), state=AlertState.closed, trigger_source=source,
                          reason="Seeded demo history."))


def _link(patient: User, cg: User, relationship: str, priority: int, share_history: bool = True) -> CaregiverLink:
    return CaregiverLink(patient_id=patient.user_id, caregiver_id=cg.user_id, status="accepted",
                         relationship_label=relationship, priority=priority, share_history=share_history,
                         created_at=real_now(), responded_at=real_now())


def _setup_aalia(session: AsyncSession, u: dict[str, User]) -> None:
    """Everything the demo needs besides the account: consent + settings, caregivers, medical plan, normal readings."""
    aalia = u["aalia@maganty.demo"]
    session.add(PatientSetting(patient_id=aalia.user_id, call_consent=True, consent_date=date.today(),
                               consent_answered_at=real_now(), language="darija",
                               share_location=True, share_medical_context=True, emergency_number="15"))
    session.add_all([_link(aalia, u["samira@maganty.demo"], "child", 0),
                     _link(aalia, u["samir@maganty.demo"], "child", 1, share_history=False),
                     DoctorLink(patient_id=aalia.user_id, doctor_id=u["karim@maganty.demo"].user_id, status="accepted",
                                created_at=real_now(), responded_at=real_now()),
                     MedicalPlan(user_id=aalia.user_id, item_type=ItemType.medicine, item="Bisoprolol", dose="5 mg (morning)",
                                 times="08:00"),
                     MedicalPlan(user_id=aalia.user_id, item_type=ItemType.food_avoid, item="Salty food"),
                     MedicalPlan(user_id=aalia.user_id, item_type=ItemType.restriction, item="Avoid heavy exercise"),
                     Reading(user_id=aalia.user_id, heart_rate=72, oxygen=97, latitude=33.5731, longitude=-7.5898,
                             time=clock.now() - timedelta(hours=1))])
    # a week of normal resting readings, so the personal baseline exists in the demo
    for day in range(1, 8):
        for hour, hr, ox in ((8, 68, 97), (14, 74, 96), (21, 70, 97)):
            session.add(Reading(user_id=aalia.user_id, heart_rate=hr + day % 3, oxygen=ox,
                                time=clock.now() - timedelta(days=day, hours=hour)))


def _setup_youssef(session: AsyncSession, u: dict[str, User]) -> None:
    """Emergency call NOT allowed: emergencies alert his caregiver in the app only."""
    y = u["youssef@maganty.demo"]
    session.add(PatientSetting(patient_id=y.user_id, call_consent=False, consent_date=None, consent_answered_at=real_now(),
                               language="fr", share_location=False, share_medical_context=True, emergency_number="15"))
    session.add_all([_link(y, u["samira@maganty.demo"], "neighbour", 0),
                     # Dr. Karim asked for access; Youssef has not answered yet
                     DoctorLink(patient_id=y.user_id, doctor_id=u["karim@maganty.demo"].user_id, status="pending",
                                created_at=real_now()),
                     MedicalPlan(user_id=y.user_id, item_type=ItemType.medicine, item="Amlodipine", dose="5 mg (evening)",
                                 times="20:00"),
                     Reading(user_id=y.user_id, heart_rate=66, oxygen=98, time=clock.now() - timedelta(hours=2))])


async def reset_demo(session: AsyncSession) -> None:
    """Fresh demo: delete every alert, reading and message; restore the demo patients' setup.
    Accounts (patients, caregivers, doctors) are kept."""
    for model in (ModelCall, Notification, CaregiverReply, Approval, Action, QuestionAnswer, AlertFeedback, AccessLog, Alert, Reading,
                  MonitoringPause, Reminder):
        await session.execute(delete(model))
    clock.reset()
    SimulatedProvider.reset()
    await session.commit()
    await seed_demo(session)  # recreate any missing demo account
    users = await _demo_users(session)
    emails = [e for e, _, role, _, _, _ in DEMO_ACCOUNTS if role == Role.patient and e in users]
    for p in (users[e] for e in emails):
        for model, col in ((CaregiverLink, CaregiverLink.patient_id), (DoctorLink, DoctorLink.patient_id),
                           (MedicalPlan, MedicalPlan.user_id), (Appointment, Appointment.user_id),
                           (PatientSetting, PatientSetting.patient_id)):
            await session.execute(delete(model).where(col == p.user_id))
    await session.flush()
    for e in emails:
        _setup(session, users, e)
    await session.commit()
