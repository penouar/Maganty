"""Patient setup: consent, caregivers, medical history (the patient fills it in himself)."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..models import AccessLog, Alert, CaregiverLink, DoctorLink, MedicalPlan, MonitoringPause, PatientSetting, Reading, Role, User
from ..schemas import AppointmentIn, CodeInviteIn, InviteIn, ReminderIn, LinkUpdateIn, MonitoringIn, OrderIn, PlanItemIn, SettingsIn
from .. import clock, links, notify, plan, reminders
from ..agent import orchestrator as orch
from ..config import get_settings as get_app_settings
from ..security import current_patient, limiter, real_now

router = APIRouter(prefix="/me", tags=["patient setup"])


def _settings_out(s: PatientSetting):
    return {"call_consent": s.call_consent, "consent_date": s.consent_date, "language": s.language,
            "consent_answered": s.consent_answered_at is not None,
            "share_location": s.share_location, "share_medical_context": s.share_medical_context,
            "emergency_number": s.emergency_number,
            "emergency_contact_name": s.emergency_contact_name, "emergency_contact_phone": s.emergency_contact_phone}


@router.get("/settings")
async def get_settings_(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    return _settings_out(await session.get(PatientSetting, u.user_id))


@router.put("/settings")
async def put_settings(body: SettingsIn, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    s = await session.get(PatientSetting, u.user_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(s, k, v)
    if body.call_consent is not None:  # yes OR no is an answer; consent_date only while consent is given
        s.consent_answered_at = real_now()
        s.consent_date = date.today() if body.call_consent else None
    if body.language:
        u.language = body.language
    await session.commit()
    return _settings_out(s)


@router.get("/onboarding")
async def onboarding_status(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    s = await session.get(PatientSetting, u.user_id)
    n_cg = sum(links.counts_toward_limit(x) for x in await _links(session, u.user_id))
    n_plan = len((await session.execute(select(MedicalPlan).where(MedicalPlan.user_id == u.user_id))).scalars().all())
    return {"onboarded": u.onboarded_at is not None, "consent_answered": s.consent_answered_at is not None,
            "call_consent": s.call_consent, "caregivers": n_cg, "plan_items": n_plan, "language": s.language}


@router.post("/onboarding/complete")
async def onboarding_complete(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """The safety step cannot be skipped: the emergency-call question must have been answered (yes or no)."""
    s = await session.get(PatientSetting, u.user_id)
    if s.consent_answered_at is None:
        raise HTTPException(409, "Answer the emergency-call question first")
    if u.onboarded_at is None:
        u.onboarded_at = real_now()
    await session.commit()
    return {"onboarded": True}


# ------------------------------------------------------------------ caregivers (phase C: invitations)
def _link_view(link: CaregiverLink, cg: User | None) -> dict:
    expired = links.invite_expired(link)
    out = {"link_id": link.link_id, "status": "expired" if link.status == links.PENDING and expired else link.status,
           "relationship": link.relationship_label, "priority": link.priority,
           "share_location": link.share_location, "share_medical_context": link.share_medical_context,
           "share_history": link.share_history,
           "created_at": link.created_at.isoformat() if link.created_at else None,
           "caregiver": ({"user_id": cg.user_id, "name": cg.name, "phone": cg.phone, "email": cg.email} if cg else None),
           "invite": None, "reachability": None}
    if link.status == links.PENDING and link.invite_code and not expired:
        out["invite"] = {"code": links.pretty_code(link.invite_code),
                         "url": f"{get_app_settings().public_base_url}/invite/{link.invite_code}",
                         "expires_at": link.invite_expires_at.isoformat() if link.invite_expires_at else None}
    if link.status == links.ACCEPTED and cg:
        out["reachability"] = links.reachability(cg)
    return out


async def _links(session: AsyncSession, patient_id: int) -> list[CaregiverLink]:
    return list((await session.execute(select(CaregiverLink).where(
        CaregiverLink.patient_id == patient_id, CaregiverLink.status != links.LinkStatus.removed.value)
        .order_by(CaregiverLink.priority, CaregiverLink.link_id))).scalars().all())


async def _check_limit(session: AsyncSession, patient_id: int) -> int:
    """Max 5 caregivers (pending + accepted). Returns the next priority number."""
    rows = await _links(session, patient_id)
    if sum(links.counts_toward_limit(x) for x in rows) >= links.MAX_CAREGIVERS:
        raise HTTPException(409, f"You can have at most {links.MAX_CAREGIVERS} caregivers")
    return max((x.priority for x in rows), default=-1) + 1


@router.get("/caregivers")
async def list_caregivers(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Every caregiver link that is not removed: pending, accepted, declined, expired - with what each one can see."""
    out = []
    for link in await _links(session, u.user_id):
        cg = await session.get(User, link.caregiver_id) if link.caregiver_id else None
        if cg is not None and cg.deleted_at is not None:
            continue
        out.append(_link_view(link, cg))
    return out


async def _find_by_contact(session: AsyncSession, contact: str, role: Role) -> User | None:
    contact = contact.strip()
    if "@" in contact:
        return (await session.execute(select(User).where(User.email == contact.lower(), User.role == role,
                                                         User.deleted_at.is_(None), User.password_hash.is_not(None)))).scalar_one_or_none()
    want = links.digits(contact)
    if len(want) < 6:
        return None
    rows = [x for x in (await session.execute(select(User).where(User.role == role, User.deleted_at.is_(None),
                                                                 User.password_hash.is_not(None)))).scalars()
            if links.digits(x.phone) == want]
    return rows[0] if len(rows) == 1 else None  # ambiguous phone number: ask for the email instead


@router.post("/caregivers/invite", status_code=201)
async def invite_caregiver(body: InviteIn, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Invite a registered caregiver by email or phone. They must accept before receiving anything."""
    limiter.hit(f"invite-search:{u.user_id}", 20, 3600)
    await orch.lock_patient(session, u.user_id)  # two taps cannot create two invitations / exceed the limit
    cg = await _find_by_contact(session, body.contact, Role.caregiver)
    if cg is None:
        raise HTTPException(404, "No caregiver account found. Share an invite link or code instead.")
    existing = (await session.execute(select(CaregiverLink).where(
        CaregiverLink.patient_id == u.user_id, CaregiverLink.caregiver_id == cg.user_id))).scalar_one_or_none()
    if existing is not None and existing.status in (links.ACCEPTED, links.PENDING):
        raise HTTPException(409, "Already your caregiver" if existing.status == links.ACCEPTED else "Already invited")
    priority = await _check_limit(session, u.user_id)
    now = real_now()
    if existing is None:
        existing = CaregiverLink(patient_id=u.user_id, caregiver_id=cg.user_id)
        session.add(existing)
    existing.status, existing.relationship_label, existing.priority = links.PENDING, body.relationship, priority
    existing.created_at, existing.responded_at = now, None
    await session.flush()
    await notify.notify_invitation(session, cg, u, existing)
    await session.commit()
    return _link_view(existing, cg)


@router.post("/caregivers/code", status_code=201)
async def invite_code(body: CodeInviteIn, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """An invite link / short code / QR for someone who may not have an account yet (single use, 7 days)."""
    await orch.lock_patient(session, u.user_id)
    priority = await _check_limit(session, u.user_id)
    for _ in range(10):
        code = links.new_code()
        if not (await session.execute(select(CaregiverLink.link_id).where(CaregiverLink.invite_code == code))).first():
            break
    now = real_now()
    link = CaregiverLink(patient_id=u.user_id, caregiver_id=None, status=links.PENDING, relationship_label=body.relationship,
                         priority=priority, invite_code=code, invite_expires_at=now + timedelta(days=links.INVITE_DAYS),
                         created_at=now)
    session.add(link)
    await session.commit()
    return _link_view(link, None)


async def _own_link(session: AsyncSession, u: User, link_id: int) -> CaregiverLink:
    link = await session.get(CaregiverLink, link_id, with_for_update=True)
    if link is None or link.patient_id != u.user_id or link.status == links.LinkStatus.removed.value:
        raise HTTPException(404, "Caregiver not found")
    return link


@router.put("/caregivers/order")
async def reorder(body: OrderIn, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Priority order (display + the order notifications go out; everyone is still alerted at once)."""
    mine = {x.link_id: x for x in await _links(session, u.user_id)}
    if set(body.link_ids) - set(mine):
        raise HTTPException(404, "Caregiver not found")
    for i, lid in enumerate(body.link_ids):
        mine[lid].priority = i
    rest = [x for lid, x in mine.items() if lid not in body.link_ids]
    for i, x in enumerate(sorted(rest, key=lambda x: (x.priority, x.link_id)), start=len(body.link_ids)):
        x.priority = i
    await session.commit()
    return await list_caregivers(u, session)


@router.put("/caregivers/{link_id}")
async def update_caregiver(link_id: int, body: LinkUpdateIn, u: User = Depends(current_patient),
                           session: AsyncSession = Depends(get_session)):
    """Relationship and what this caregiver may see. Effective on their next request."""
    link = await _own_link(session, u, link_id)
    data = body.model_dump(exclude_unset=True)
    if "relationship" in data:
        link.relationship_label = data.pop("relationship")
    for k, v in data.items():
        if v is not None:
            setattr(link, k, v)
    await session.commit()
    cg = await session.get(User, link.caregiver_id) if link.caregiver_id else None
    return _link_view(link, cg)


@router.delete("/caregivers/{link_id}", status_code=204)
async def remove_caregiver(link_id: int, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Remove a caregiver or cancel an invitation, effective immediately (they lose access on their next request)."""
    link = await _own_link(session, u, link_id)
    link.status, link.invite_code, link.responded_at = links.LinkStatus.removed.value, None, real_now()
    await session.commit()


# ------------------------------------------------------------------ doctors (phase C: the patient approves)
async def _own_doctor_link(session: AsyncSession, u: User, link_id: int) -> DoctorLink:
    link = await session.get(DoctorLink, link_id, with_for_update=True)
    if link is None or link.patient_id != u.user_id or link.status in (links.LinkStatus.removed.value,
                                                                         links.LinkStatus.declined.value):
        raise HTTPException(404, "Doctor not found")
    return link


@router.get("/doctors")
async def list_doctors(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(DoctorLink, User).join(User, User.user_id == DoctorLink.doctor_id).where(
        DoctorLink.patient_id == u.user_id, DoctorLink.status.in_([links.PENDING, links.ACCEPTED]),
        User.deleted_at.is_(None)).order_by(DoctorLink.link_id))).all()
    return [{"link_id": l.link_id, "status": l.status, "doctor": {"name": d.name, "email": d.email, "phone": d.phone},
             "created_at": l.created_at.isoformat() if l.created_at else None} for l, d in rows]


@router.post("/doctors/{link_id}/approve")
async def approve_doctor(link_id: int, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    link = await _own_doctor_link(session, u, link_id)
    if link.status != links.PENDING:
        raise HTTPException(409, "Not a pending request")
    link.status, link.responded_at = links.ACCEPTED, real_now()
    await session.commit()
    return {"status": link.status}


@router.post("/doctors/{link_id}/decline")
async def decline_doctor(link_id: int, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    link = await _own_doctor_link(session, u, link_id)
    link.status, link.responded_at = links.LinkStatus.declined.value, real_now()
    await session.commit()
    return {"status": link.status}


@router.delete("/doctors/{link_id}", status_code=204)
async def remove_doctor(link_id: int, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    link = await _own_doctor_link(session, u, link_id)
    link.status, link.responded_at = links.LinkStatus.removed.value, real_now()
    await session.commit()


@router.get("/medical-plan")
async def get_plan(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    return await plan.items(session, u.user_id)


@router.post("/medical-plan", status_code=201)
async def add_plan(body: PlanItemIn, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    return await plan.add_item(session, u.user_id, body)


@router.delete("/medical-plan/{plan_id}", status_code=204)
async def delete_plan(plan_id: int, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    await plan.delete_item(session, u.user_id, plan_id)


@router.get("/appointments")
async def get_appointments(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    return await plan.appointments(session, u.user_id)


@router.post("/appointments", status_code=201)
async def add_appointment(body: AppointmentIn, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    return await plan.add_appointment(session, u.user_id, body)


@router.delete("/appointments/{appointment_id}", status_code=204)
async def delete_appointment(appointment_id: int, u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    await plan.delete_appointment(session, u.user_id, appointment_id)


# ------------------------------------------------------------------ reminders (phase F)
@router.get("/reminders")
async def get_reminders(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Due now (home screen cards) and today's medicine log (Taken / Later / missed)."""
    await reminders.generate_for(session, u.user_id, clock.now())
    await session.commit()
    return {"active": await reminders.active(session, u.user_id), "today": await reminders.today_log(session, u.user_id)}


@router.post("/reminders/{reminder_id}")
async def answer_reminder(reminder_id: int, body: ReminderIn, u: User = Depends(current_patient),
                          session: AsyncSession = Depends(get_session)):
    try:
        r = await reminders.respond(session, u, reminder_id, body.action)
    except LookupError:
        raise HTTPException(404, "Reminder not found")
    except ValueError as e:
        raise HTTPException(409, str(e))
    return reminders.view(r)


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


# ------------------------------------------------------------------ privacy (phase D): who saw my data, export
@router.get("/access-log")
async def access_log(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Who looked at my data (caregivers opening an alert or my history, doctors opening my record), newest first."""
    rows = (await session.execute(select(AccessLog, User).join(User, User.user_id == AccessLog.viewer_id)
                                  .where(AccessLog.patient_id == u.user_id).order_by(AccessLog.log_id.desc()).limit(100))).all()
    return [{"who": v.name, "role": v.role.value, "what": a.what, "alert_id": a.alert_id,
             "at": clock.aware(a.created_at).isoformat()} for a, v in rows]


@router.get("/export")
async def export(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    """Everything stored about me, as JSON (GDPR-style data export). Audio is never stored, so there is none."""
    iso = lambda d: clock.aware(d).isoformat() if d else None
    st = await session.get(PatientSetting, u.user_id)
    readings = (await session.execute(select(Reading).where(Reading.user_id == u.user_id).order_by(Reading.time))).scalars().all()
    alerts = (await session.execute(orch._alert_query().where(Alert.user_id == u.user_id).order_by(Alert.alert_id))).scalars().all()
    plan = (await session.execute(select(MedicalPlan).where(MedicalPlan.user_id == u.user_id))).scalars().all()
    return {
        "exported_at": real_now().isoformat(),
        "account": {"name": u.name, "email": u.email, "phone": u.phone, "language": u.language, "created_at": iso(u.created_at)},
        "settings": _settings_out(st) if st else None,
        "caregivers": await list_caregivers(u, session),
        "doctors": await list_doctors(u, session),
        "medical_plan": [{"type": p.item_type.value, "item": p.item} for p in plan],
        "readings": [{"time": iso(r.time), "heart_rate": r.heart_rate, "oxygen": r.oxygen, "latitude": r.latitude,
                      "longitude": r.longitude} for r in readings],
        "alerts": [{"alert_id": a.alert_id, "time": iso(a.time), "trigger": a.trigger_source,
                    "outcome": a.outcome.value if a.outcome else None, "reason": a.reason,
                    "questions": [{"question": q.question, "answer": q.answer, "source": q.answer_source,
                                   "transcript": q.transcript} for q in a.questions],
                    "actions": [{"tool": x.tool.value, "status": x.status.value,
                                 "approval": x.approval.decision.value if x.approval else None} for x in a.actions]}
                   for a in alerts],
        "access_log": await access_log(u, session),
    }
