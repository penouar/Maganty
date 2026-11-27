"""Demo data: Aalia (patient) with two caregivers, a medical plan, and call consent."""
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from . import clock
from .models import (
    Action, Alert, Approval, CaregiverLink, CaregiverReply, ItemType, MedicalPlan, ModelCall, MonitoringPause, Notification,
    PatientSetting,
    QuestionAnswer, Reading, Role, User,
)
from .providers import SimulatedProvider
from .security import hash_password

DEMO_PASSWORD = "demo1234"


async def seed_demo(session: AsyncSession) -> None:
    if (await session.execute(select(User).where(User.email == "aalia@maganty.demo"))).scalar_one_or_none():
        return
    aalia = User(name="Aalia", role=Role.patient, phone="+212600000001", email="aalia@maganty.demo",
                 password_hash=hash_password(DEMO_PASSWORD))
    samira = User(name="Samira", role=Role.caregiver, phone="+212600000002", email="samira@maganty.demo",
                  password_hash=hash_password(DEMO_PASSWORD))
    samir = User(name="Samir", role=Role.caregiver, phone="+212600000003", email="samir@maganty.demo",
                 password_hash=hash_password(DEMO_PASSWORD))
    session.add_all([aalia, samira, samir])
    await session.flush()
    _add_demo_setup(session, aalia, samira, samir)
    await session.commit()


def _add_demo_setup(session: AsyncSession, aalia: User, samira: User, samir: User) -> None:
    """Everything the demo needs besides the accounts: consent + settings, caregivers, medical plan, a normal reading."""
    session.add(PatientSetting(patient_id=aalia.user_id, call_consent=True, consent_date=date.today(), language="darija",
                               share_location=True, share_medical_context=True, emergency_number="15"))
    session.add_all([CaregiverLink(patient_id=aalia.user_id, caregiver_id=samira.user_id),
                     CaregiverLink(patient_id=aalia.user_id, caregiver_id=samir.user_id),
                     MedicalPlan(user_id=aalia.user_id, item_type=ItemType.medicine, item="Bisoprolol 5 mg (morning)"),
                     MedicalPlan(user_id=aalia.user_id, item_type=ItemType.restriction, item="Avoid heavy exercise"),
                     Reading(user_id=aalia.user_id, heart_rate=72, oxygen=97, latitude=33.5731, longitude=-7.5898,
                             time=clock.now() - timedelta(hours=1))])
    # a week of normal resting readings, so the personal baseline exists in the demo
    for day in range(1, 8):
        for hour, hr, ox in ((8, 68, 97), (14, 74, 96), (21, 70, 97)):
            session.add(Reading(user_id=aalia.user_id, heart_rate=hr + day % 3, oxygen=ox,
                                time=clock.now() - timedelta(days=day, hours=hour)))


async def reset_demo(session: AsyncSession) -> None:
    """Fresh demo: delete every alert, reading and message; restore the demo patient's setup.
    Accounts (patients, caregivers) are kept."""
    for model in (ModelCall, Notification, CaregiverReply, Approval, Action, QuestionAnswer, Alert, Reading, MonitoringPause):
        await session.execute(delete(model))
    clock.reset()
    SimulatedProvider.reset()
    demo = {u.email: u for u in (await session.execute(select(User).where(User.email.in_(
        ["aalia@maganty.demo", "samira@maganty.demo", "samir@maganty.demo"])))).scalars()}
    if len(demo) < 3:  # a demo account is missing: recreate the demo data from scratch
        await session.commit()
        if "aalia@maganty.demo" not in demo:
            await seed_demo(session)
            return
    aalia = demo["aalia@maganty.demo"]
    for model, col in ((CaregiverLink, CaregiverLink.patient_id), (MedicalPlan, MedicalPlan.user_id),
                       (PatientSetting, PatientSetting.patient_id)):
        await session.execute(delete(model).where(col == aalia.user_id))
    for email, name, phone in (("samira@maganty.demo", "Samira", "+212600000002"),
                               ("samir@maganty.demo", "Samir", "+212600000003")):
        if email not in demo:
            demo[email] = User(name=name, role=Role.caregiver, phone=phone, email=email,
                               password_hash=hash_password(DEMO_PASSWORD))
            session.add(demo[email])
    await session.flush()
    _add_demo_setup(session, aalia, demo["samira@maganty.demo"], demo["samir@maganty.demo"])
    await session.commit()
