"""Invite links / short codes / QR codes (phase C).

A patient creates a code; the caregiver opens /invite/<code>, sees who invites them, and accepts (signing in or
creating an account in the same flow). A code is single-use and expires after 7 days. Accepting is the caregiver's
consent; until then nothing is shared."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import links
from ..config import get_settings
from ..db import get_session
from ..models import CaregiverLink, User
from ..security import client_ip, current_caregiver, limiter, real_now

router = APIRouter(prefix="/invites", tags=["invitations"])


async def find_invite(session: AsyncSession, code: str, *, lock: bool = False) -> CaregiverLink:
    q = select(CaregiverLink).where(CaregiverLink.invite_code == links.normalize_code(code),
                                    CaregiverLink.status == links.PENDING, CaregiverLink.caregiver_id.is_(None))
    if lock:
        q = q.with_for_update()
    link = (await session.execute(q)).scalar_one_or_none()
    if link is None or links.invite_expired(link):
        raise HTTPException(404, "This invitation is invalid, already used or expired")
    patient = await session.get(User, link.patient_id)
    if patient is None or patient.deleted_at is not None:
        raise HTTPException(404, "This invitation is invalid, already used or expired")
    return link


async def bind_invite(session: AsyncSession, link: CaregiverLink, cg: User) -> CaregiverLink:
    """The caregiver accepts a code invitation. If they were already linked to this patient (any status), that
    link is re-used (one link per pair) and the code link is closed. The code cannot be used again."""
    now = real_now()
    existing = (await session.execute(select(CaregiverLink).where(
        CaregiverLink.patient_id == link.patient_id, CaregiverLink.caregiver_id == cg.user_id).with_for_update())).scalar_one_or_none()
    if existing is not None:
        if existing.status != links.ACCEPTED:
            existing.status, existing.responded_at = links.ACCEPTED, now
            existing.relationship_label = link.relationship_label or existing.relationship_label
            existing.priority = link.priority
        link.status, link.invite_code, link.responded_at = links.LinkStatus.removed.value, None, now
        return existing
    link.caregiver_id, link.status, link.responded_at, link.invite_code = cg.user_id, links.ACCEPTED, now, None
    return link


@router.get("/{code}")
async def invite_info(code: str, request: Request, session: AsyncSession = Depends(get_session)):
    """Public: who is inviting (first name only) - shown before signing in or creating an account."""
    limiter.hit("invite:" + client_ip(request), get_settings().rate_login_per_ip, 300)  # codes cannot be guessed fast
    link = await find_invite(session, code)
    patient = await session.get(User, link.patient_id)
    return {"patient_name": patient.name.split()[0], "relationship": link.relationship_label,
            "expires_at": link.invite_expires_at.isoformat() if link.invite_expires_at else None}


@router.post("/{code}/accept")
async def accept_invite(code: str, request: Request, cg: User = Depends(current_caregiver),
                        session: AsyncSession = Depends(get_session)):
    limiter.hit("invite:" + client_ip(request), get_settings().rate_login_per_ip, 300)
    link = await bind_invite(session, await find_invite(session, code, lock=True), cg)
    patient = await session.get(User, link.patient_id)
    await session.commit()
    return {"status": link.status, "patient": {"user_id": patient.user_id, "name": patient.name}}


@router.post("/{code}/decline")
async def decline_invite(code: str, request: Request, cg: User = Depends(current_caregiver),
                         session: AsyncSession = Depends(get_session)):
    limiter.hit("invite:" + client_ip(request), get_settings().rate_login_per_ip, 300)
    link = await find_invite(session, code, lock=True)
    link.status, link.invite_code, link.responded_at = links.LinkStatus.declined.value, None, real_now()
    await session.commit()
    return {"status": link.status}
