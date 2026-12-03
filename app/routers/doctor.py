"""Doctor app (phase C): ask a patient for access; once the patient approves, edit their medical plan and read
their alert history. Doctors NEVER receive live alerts and never see an alert that is still running."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import links, plan, views
from ..db import get_session
from ..models import DoctorLink, MedicalPlan, Role, User
from ..schemas import AppointmentIn, DoctorRequestIn, PlanItemIn
from ..security import current_doctor, limiter, real_now
from .setup import _find_by_contact

router = APIRouter(prefix="/doctor", tags=["doctor"])


async def _patient(session: AsyncSession, doctor: User, patient_id: int) -> User:
    """Only a patient who APPROVED this doctor (404 otherwise: no hint that the patient exists)."""
    if not await links.doctor_link(session, patient_id, doctor.user_id):
        raise HTTPException(404, "Patient not found")
    p = await session.get(User, patient_id)
    if p is None or p.deleted_at is not None:
        raise HTTPException(404, "Patient not found")
    return p


@router.post("/requests", status_code=201)
async def request_access(body: DoctorRequestIn, d: User = Depends(current_doctor), session: AsyncSession = Depends(get_session)):
    limiter.hit(f"doctor-request:{d.user_id}", 20, 3600)
    p = await _find_by_contact(session, body.contact, Role.patient)
    if p is None:
        raise HTTPException(404, "No patient account found with this email or phone")
    link = (await session.execute(select(DoctorLink).where(
        DoctorLink.patient_id == p.user_id, DoctorLink.doctor_id == d.user_id).with_for_update())).scalar_one_or_none()
    if link is not None and link.status in (links.ACCEPTED, links.PENDING):
        raise HTTPException(409, "Already linked" if link.status == links.ACCEPTED else "Request already sent")
    if link is None:
        link = DoctorLink(patient_id=p.user_id, doctor_id=d.user_id)
        session.add(link)
    link.status, link.created_at, link.responded_at = links.PENDING, real_now(), None
    await session.commit()
    return {"link_id": link.link_id, "status": link.status, "patient": {"name": p.name}}


@router.get("/patients")
async def my_patients(d: User = Depends(current_doctor), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(DoctorLink, User).join(User, User.user_id == DoctorLink.patient_id).where(
        DoctorLink.doctor_id == d.user_id, DoctorLink.status.in_([links.PENDING, links.ACCEPTED]),
        User.deleted_at.is_(None)).order_by(User.name))).all()
    return [{"link_id": l.link_id, "status": l.status,
             "patient": {"user_id": p.user_id, "name": p.name, **({"phone": p.phone} if l.status == links.ACCEPTED else {})}}
            for l, p in rows]


@router.get("/patients/{patient_id}")
async def patient_detail(patient_id: int, d: User = Depends(current_doctor), session: AsyncSession = Depends(get_session)):
    p = await _patient(session, d, patient_id)
    items = await plan.items(session, p.user_id)
    links.log_access(session, p.user_id, d.user_id, "record")
    await session.commit()
    return {"patient": {"user_id": p.user_id, "name": p.name, "phone": p.phone},
            "plan": items, "appointments": await plan.appointments(session, p.user_id),
            "history": await views.closed_history(session, p.user_id)}


@router.get("/patients/{patient_id}/plan")
async def get_plan(patient_id: int, d: User = Depends(current_doctor), session: AsyncSession = Depends(get_session)):
    p = await _patient(session, d, patient_id)
    return {"items": await plan.items(session, p.user_id), "appointments": await plan.appointments(session, p.user_id)}


@router.post("/patients/{patient_id}/plan", status_code=201)
async def add_plan_item(patient_id: int, body: PlanItemIn, d: User = Depends(current_doctor),
                        session: AsyncSession = Depends(get_session)):
    p = await _patient(session, d, patient_id)
    links.log_access(session, p.user_id, d.user_id, "plan_change")
    return await plan.add_item(session, p.user_id, body)


@router.delete("/patients/{patient_id}/plan/{plan_id}", status_code=204)
async def delete_plan_item(patient_id: int, plan_id: int, d: User = Depends(current_doctor),
                           session: AsyncSession = Depends(get_session)):
    p = await _patient(session, d, patient_id)
    links.log_access(session, p.user_id, d.user_id, "plan_change")
    await plan.delete_item(session, p.user_id, plan_id)


@router.post("/patients/{patient_id}/appointments", status_code=201)
async def add_appointment(patient_id: int, body: AppointmentIn, d: User = Depends(current_doctor),
                          session: AsyncSession = Depends(get_session)):
    p = await _patient(session, d, patient_id)
    links.log_access(session, p.user_id, d.user_id, "plan_change")
    return await plan.add_appointment(session, p.user_id, body)


@router.delete("/patients/{patient_id}/appointments/{appointment_id}", status_code=204)
async def delete_appointment(patient_id: int, appointment_id: int, d: User = Depends(current_doctor),
                             session: AsyncSession = Depends(get_session)):
    p = await _patient(session, d, patient_id)
    links.log_access(session, p.user_id, d.user_id, "plan_change")
    await plan.delete_appointment(session, p.user_id, appointment_id)


@router.get("/patients/{patient_id}/history")
async def history(patient_id: int, d: User = Depends(current_doctor), session: AsyncSession = Depends(get_session)):
    p = await _patient(session, d, patient_id)
    links.log_access(session, p.user_id, d.user_id, "history")
    await session.commit()
    return await views.closed_history(session, p.user_id)
