"""Demo data (only when SEED_DEMO_DATA=true and never in production mode).

Aalia: patient, emergency call ON, two caregivers (Samira, Samir), a medical plan, a week of normal readings.
Youssef: patient, emergency call OFF (shows the "no call" warning and behaviour), one caregiver (Samira).
Samira, Samir: caregivers. Dr. Karim: doctor (doctor tools come with caregiver/doctor linking).
Phase E adds more patient profiles."""
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from . import clock
from .models import (
    AccessLog, Action, Alert, AlertFeedback, Approval, CaregiverLink, CaregiverReply, DoctorLink, ItemType, MedicalPlan, ModelCall, MonitoringPause, Notification,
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
    if "aalia@maganty.demo" in created:
        _setup_aalia(session, users)
    if "youssef@maganty.demo" in created:
        _setup_youssef(session, users)
    await session.commit()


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
                     MedicalPlan(user_id=aalia.user_id, item_type=ItemType.medicine, item="Bisoprolol 5 mg (morning)"),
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
                     MedicalPlan(user_id=y.user_id, item_type=ItemType.medicine, item="Amlodipine 5 mg (evening)"),
                     Reading(user_id=y.user_id, heart_rate=66, oxygen=98, time=clock.now() - timedelta(hours=2))])


async def reset_demo(session: AsyncSession) -> None:
    """Fresh demo: delete every alert, reading and message; restore the demo patients' setup.
    Accounts (patients, caregivers, doctors) are kept."""
    for model in (ModelCall, Notification, CaregiverReply, Approval, Action, QuestionAnswer, AlertFeedback, AccessLog, Alert, Reading,
                  MonitoringPause):
        await session.execute(delete(model))
    clock.reset()
    SimulatedProvider.reset()
    await session.commit()
    await seed_demo(session)  # recreate any missing demo account
    users = await _demo_users(session)
    patients = [users[e] for e in ("aalia@maganty.demo", "youssef@maganty.demo") if e in users]
    for p in patients:
        for model, col in ((CaregiverLink, CaregiverLink.patient_id), (DoctorLink, DoctorLink.patient_id),
                           (MedicalPlan, MedicalPlan.user_id),
                           (PatientSetting, PatientSetting.patient_id)):
            await session.execute(delete(model).where(col == p.user_id))
    await session.flush()
    _setup_aalia(session, users)
    _setup_youssef(session, users)
    await session.commit()
