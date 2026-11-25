"""Demo data: Aalia (patient) with two caregivers, a medical plan, and call consent."""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import clock
from .models import CaregiverLink, ItemType, MedicalPlan, PatientSetting, Reading, Role, User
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
    session.add(PatientSetting(patient_id=aalia.user_id, call_consent=True, consent_date=date.today(), language="darija",
                               share_location=True, share_medical_context=True, emergency_number="15"))
    session.add_all([CaregiverLink(patient_id=aalia.user_id, caregiver_id=samira.user_id),
                     CaregiverLink(patient_id=aalia.user_id, caregiver_id=samir.user_id),
                     MedicalPlan(user_id=aalia.user_id, item_type=ItemType.medicine, item="Bisoprolol 5 mg (morning)"),
                     MedicalPlan(user_id=aalia.user_id, item_type=ItemType.restriction, item="Avoid heavy exercise"),
                     Reading(user_id=aalia.user_id, heart_rate=72, oxygen=97, latitude=33.5731, longitude=-7.5898,
                             time=clock.now() - timedelta(hours=1))])
    await session.commit()
