"""Patient setup: consent, caregivers, medical history (the patient fills it in himself)."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..models import CaregiverLink, MedicalPlan, MonitoringPause, PatientSetting, Role, User
from ..schemas import CaregiverIn, MonitoringIn, PlanItemIn, SettingsIn
from ..security import current_patient, hash_password

router = APIRouter(prefix="/me", tags=["patient setup"])


def _settings_out(s: PatientSetting):
    return {"call_consent": s.call_consent, "consent_date": s.consent_date, "language": s.language,
            "share_location": s.share_location, "share_medical_context": s.share_medical_context,
            "emergency_number": s.emergency_number}


@router.get("/settings")
async def get_settings_(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    return _settings_out(await session.get(PatientSetting, u.user_id))


@router.put("/settings")
async def put_settings(body: SettingsIn, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    s = await session.get(PatientSetting, u.user_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(s, k, v)
    if body.call_consent:
        s.consent_date = date.today()
    await session.commit()
    return _settings_out(s)


@router.get("/caregivers")
async def list_caregivers(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(User).join(CaregiverLink, CaregiverLink.caregiver_id == User.user_id)
                                  .where(CaregiverLink.patient_id == u.user_id))).scalars().all()
    return [{"user_id": c.user_id, "name": c.name, "phone": c.phone, "email": c.email} for c in rows]


@router.post("/caregivers", status_code=201)
async def add_caregiver(body: CaregiverIn, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    cg = (await session.execute(select(User).where(User.email == body.email))).scalar_one_or_none()
    if cg and cg.role != Role.caregiver:
        raise HTTPException(409, "That email belongs to a patient account")
    if not cg:
        if not body.password:
            raise HTTPException(422, "A password is required for a new caregiver account")
        cg = User(name=body.name, phone=body.phone, email=body.email, role=Role.caregiver,
                  password_hash=hash_password(body.password) if body.password else None)
        session.add(cg)
        await session.flush()
    exists = (await session.execute(select(CaregiverLink).where(
        CaregiverLink.patient_id == u.user_id, CaregiverLink.caregiver_id == cg.user_id))).scalar_one_or_none()
    if not exists:
        session.add(CaregiverLink(patient_id=u.user_id, caregiver_id=cg.user_id))
    await session.commit()
    return {"user_id": cg.user_id, "name": cg.name, "phone": cg.phone}


@router.delete("/caregivers/{caregiver_id}", status_code=204)
async def remove_caregiver(caregiver_id: int, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    await session.execute(delete(CaregiverLink).where(CaregiverLink.patient_id == u.user_id,
                                                      CaregiverLink.caregiver_id == caregiver_id))
    await session.commit()


@router.get("/medical-plan")
async def get_plan(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(MedicalPlan).where(MedicalPlan.user_id == u.user_id))).scalars().all()
    return [{"plan_id": p.plan_id, "item_type": p.item_type.value, "item": p.item} for p in rows]


@router.post("/medical-plan", status_code=201)
async def add_plan(body: PlanItemIn, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    p = MedicalPlan(user_id=u.user_id, item_type=body.item_type, item=body.item)
    session.add(p)
    await session.commit()
    return {"plan_id": p.plan_id, "item_type": p.item_type.value, "item": p.item}


@router.delete("/medical-plan/{plan_id}", status_code=204)
async def delete_plan(plan_id: int, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    await session.execute(delete(MedicalPlan).where(MedicalPlan.plan_id == plan_id, MedicalPlan.user_id == u.user_id))
    await session.commit()


@router.put("/monitoring")
async def set_monitoring(body: MonitoringIn, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Pause / resume monitoring. While paused, watch readings start no check-in; caregivers can see it."""
    row = await session.get(MonitoringPause, u.user_id)
    if body.paused and row is None:
        session.add(MonitoringPause(patient_id=u.user_id))
    elif not body.paused and row is not None:
        await session.delete(row)
    await session.commit()
    return {"paused": body.paused}
