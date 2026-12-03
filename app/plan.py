"""Phase F: the health plan (medicines with dose and reminder times, foods to eat / avoid, activities to avoid,
restrictions) and appointments - shared by the patient and an approved doctor."""
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from . import clock
from .models import Appointment, MedicalPlan
from .reminders import parse_times
from .schemas import AppointmentIn, PlanItemIn


def item_view(p: MedicalPlan) -> dict:
    return {"plan_id": p.plan_id, "item_type": p.item_type.value, "item": p.item, "dose": p.dose,
            "times": parse_times(p.times), "notes": p.notes}


def appointment_view(a: Appointment) -> dict:
    return {"appointment_id": a.appointment_id, "title": a.title, "at": clock.aware(a.at).isoformat(), "place": a.place,
            "notes": a.notes, "attended": a.attended}


async def items(session: AsyncSession, user_id: int) -> list[dict]:
    rows = (await session.execute(select(MedicalPlan).where(MedicalPlan.user_id == user_id)
                                  .order_by(MedicalPlan.item_type, MedicalPlan.plan_id))).scalars().all()
    return [item_view(p) for p in rows]


async def add_item(session: AsyncSession, user_id: int, body: PlanItemIn) -> dict:
    times = (",".join(body.times) or None) if body.item_type.value == "medicine" else None  # reminders: medicines only
    p = MedicalPlan(user_id=user_id, item_type=body.item_type, item=body.item, dose=body.dose, times=times, notes=body.notes)
    session.add(p)
    await session.commit()
    return item_view(p)


async def delete_item(session: AsyncSession, user_id: int, plan_id: int) -> None:
    await session.execute(delete(MedicalPlan).where(MedicalPlan.plan_id == plan_id, MedicalPlan.user_id == user_id))
    await session.commit()


async def appointments(session: AsyncSession, user_id: int) -> list[dict]:
    rows = (await session.execute(select(Appointment).where(Appointment.user_id == user_id)
                                  .order_by(Appointment.at.desc()).limit(50))).scalars().all()
    return [appointment_view(a) for a in rows]


async def add_appointment(session: AsyncSession, user_id: int, body: AppointmentIn) -> dict:
    a = Appointment(user_id=user_id, title=body.title, at=clock.aware(body.at), place=body.place, notes=body.notes)
    session.add(a)
    await session.commit()
    return appointment_view(a)


async def delete_appointment(session: AsyncSession, user_id: int, appointment_id: int) -> None:
    await session.execute(delete(Appointment).where(Appointment.appointment_id == appointment_id, Appointment.user_id == user_id))
    await session.commit()
