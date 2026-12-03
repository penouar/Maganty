"""Who may receive a patient's alerts and see their data (phase C).

The single rule: only ACCEPTED links count. Every place that alerts caregivers or shows patient data goes through
the helpers below, so a pending / declined / removed link never receives anything, and removing a caregiver takes
effect on their very next request."""
import re
import secrets
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import clock, realtime
from .models import AccessLog, CaregiverLink, DoctorLink, LinkStatus, User
from .security import real_now

ACCEPTED = LinkStatus.accepted.value
PENDING = LinkStatus.pending.value
MAX_CAREGIVERS = 5  # pending + accepted, per patient
INVITE_DAYS = 7
RECENT_HOURS = 24  # "opened the app recently"
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L: easy to read aloud and type


def new_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))


def normalize_code(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", code.upper())


def pretty_code(code: str) -> str:
    return f"{code[:4]}-{code[4:]}"


def digits(phone: str | None) -> str:
    return re.sub(r"\D", "", phone or "")


def _aware(d: datetime | None) -> datetime | None:
    return clock.aware(d) if d else None


def invite_expired(link: CaregiverLink) -> bool:
    return link.caregiver_id is None and link.invite_expires_at is not None and _aware(link.invite_expires_at) <= real_now()


def counts_toward_limit(link: CaregiverLink) -> bool:
    return link.status == ACCEPTED or (link.status == PENDING and not invite_expired(link))


async def accepted_caregivers(session: AsyncSession, patient_id: int) -> list[tuple[User, CaregiverLink]]:
    """Accepted caregivers in the patient's priority order. Everyone in this list is alerted AT ONCE (priority is the
    order, never a delay: waiting for caregiver #1 before #2 would slow help down)."""
    rows = (await session.execute(
        select(User, CaregiverLink).join(CaregiverLink, CaregiverLink.caregiver_id == User.user_id)
        .where(CaregiverLink.patient_id == patient_id, CaregiverLink.status == ACCEPTED, User.deleted_at.is_(None))
        .order_by(CaregiverLink.priority, CaregiverLink.link_id))).all()
    return [(u, link) for u, link in rows]


async def caregiver_link(session: AsyncSession, patient_id: int, caregiver_id: int) -> CaregiverLink | None:
    """The ACCEPTED link between this caregiver and this patient, or None."""
    return (await session.execute(select(CaregiverLink).where(
        CaregiverLink.patient_id == patient_id, CaregiverLink.caregiver_id == caregiver_id,
        CaregiverLink.status == ACCEPTED))).scalar_one_or_none()


async def doctor_link(session: AsyncSession, patient_id: int, doctor_id: int) -> DoctorLink | None:
    return (await session.execute(select(DoctorLink).where(
        DoctorLink.patient_id == patient_id, DoctorLink.doctor_id == doctor_id,
        DoctorLink.status == ACCEPTED))).scalar_one_or_none()


def reachability(u: User) -> dict:
    """What the patient sees about each caregiver: connected right now, when the app was last opened, and whether
    the browser allows notifications. Only what we actually observed - never 'probably reachable'."""
    seen = _aware(u.last_seen_at)
    live = realtime.is_connected(u.user_id)
    recent = bool(seen and real_now() - seen < timedelta(hours=RECENT_HOURS))
    return {"live": live, "last_seen": seen.isoformat() if seen else None, "notifications": u.notif_permission,
            "reachable": (live or recent) and u.notif_permission != "denied"}


def log_access(session: AsyncSession, patient_id: int, viewer_id: int, what: str, alert_id: int | None = None) -> None:
    """'Who saw my data': record that a caregiver / doctor looked at this patient's data (committed with the request)."""
    session.add(AccessLog(patient_id=patient_id, viewer_id=viewer_id, what=what, alert_id=alert_id, created_at=real_now()))


async def touch(session: AsyncSession, u: User) -> None:
    """Record that this user opened the app (at most once a minute, to avoid a write per request)."""
    now = real_now()
    if u.last_seen_at is None or now - _aware(u.last_seen_at) > timedelta(seconds=60):
        u.last_seen_at = now
        await session.commit()
