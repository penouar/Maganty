"""Phase F: medicine, restriction and appointment reminders.

* Each medicine with reminder times ("08:00,20:00", the patient's local time) gets a reminder at each time:
  Taken / Later (snooze 30 min). Not confirmed within 60 min (after "Later" too) -> missed.
* After `missed_doses_alert` missed doses in a row, the patient's ACCEPTED caregivers get an in-app notification
  (normal priority: a missed dose is not an emergency).
* Restrictions / foods / activities to avoid: one reminder a day (09:00). Appointments: 24 h and 2 h before, then
  "did you go?" one hour after - the answer feeds the model's facts (appointment_attended).
* The adherence of today (taken / missed) feeds the model's facts (medicine_taken_today).
PENDING CLINICAL REVIEW: every delay and count above is a placeholder (see config)."""
import logging
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import clock, notify
from .config import get_settings
from .models import Appointment, ItemType, MedicalPlan, PatientSetting, Reminder, User

log = logging.getLogger("maganty.reminders")
TIP_TYPES = (ItemType.restriction, ItemType.food_avoid, ItemType.activity_avoid)
ACTIONS = {"medicine": {"taken", "later"}, "restriction": {"seen"}, "appointment": {"seen"}, "attended": {"yes", "no"}}


def _tz(offset_minutes: int | None = None):
    """The patient's local time: their DEVICE offset when the app reported it (time-zone databases disagree,
    e.g. for Morocco), else the configured TIMEZONE, else UTC."""
    if offset_minutes is not None:
        return timezone(timedelta(minutes=offset_minutes))
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(get_settings().timezone)
    except Exception:  # no tz database: UTC
        return timezone.utc


async def tz_for(session: AsyncSession, user_id: int):
    st = await session.get(PatientSetting, user_id)
    return _tz(st.utc_offset_minutes if st else None)


def local_date(now: datetime, tz=None) -> date:
    return now.astimezone(tz or _tz()).date()


def at_local(d: date, hhmm: str, tz=None) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime.combine(d, time(h, m), tzinfo=tz or _tz()).astimezone(timezone.utc)


def parse_times(times: str | None) -> list[str]:
    return [t.strip() for t in (times or "").split(",") if t.strip()]


async def _ensure(session: AsyncSession, have: set, user_id: int, kind: str, ref_id: int, title: str, due: datetime) -> None:
    key = (kind, ref_id, due)
    if key in have:
        return
    have.add(key)
    session.add(Reminder(user_id=user_id, kind=kind, ref_id=ref_id, title=title[:200], due_at=due, status="pending"))


async def generate_for(session: AsyncSession, user_id: int, now: datetime) -> None:
    """Create today's reminders that are due (never one whose dose time is already too old to be fair)."""
    s = get_settings()
    tz = await tz_for(session, user_id)
    today = local_date(now, tz)
    day_start = at_local(today, "00:00", tz)
    rows = (await session.execute(select(Reminder.kind, Reminder.ref_id, Reminder.due_at).where(
        Reminder.user_id == user_id, Reminder.due_at >= day_start - timedelta(days=2)))).all()
    have = {(k, r, clock.aware(d)) for k, r, d in rows}
    plan = (await session.execute(select(MedicalPlan).where(MedicalPlan.user_id == user_id))).scalars().all()
    for p in plan:
        if p.item_type == ItemType.medicine:
            for t in parse_times(p.times):
                due = at_local(today, t, tz)
                if due <= now and now - due < timedelta(minutes=s.reminder_missed_minutes):
                    title = f"{p.item}{' - ' + p.dose if p.dose else ''}"
                    await _ensure(session, have, user_id, "medicine", p.plan_id, title, due)
        elif p.item_type in TIP_TYPES:
            due = at_local(today, s.restriction_reminder_time, tz)
            if due <= now:
                await _ensure(session, have, user_id, "restriction", p.plan_id, p.item, due)
    appts = (await session.execute(select(Appointment).where(
        Appointment.user_id == user_id, Appointment.at >= now - timedelta(days=2)))).scalars().all()
    for a in appts:
        at = clock.aware(a.at)
        for before in (timedelta(hours=24), timedelta(hours=2)):
            if at - before <= now < at:
                await _ensure(session, have, user_id, "appointment", a.appointment_id, a.title, at - before)
        if a.attended is None and at + timedelta(hours=1) <= now < at + timedelta(days=2):
            await _ensure(session, have, user_id, "attended", a.appointment_id, a.title, at + timedelta(hours=1))


async def sweep(session: AsyncSession, now: datetime | None = None) -> int:
    """Scheduler step (every 30 s): create due reminders, mark missed doses, tell caregivers about repeated misses."""
    s, now = get_settings(), now or clock.now()
    users = set((await session.execute(select(MedicalPlan.user_id).distinct())).scalars()) | \
        set((await session.execute(select(Appointment.user_id).where(Appointment.at >= now - timedelta(days=2)).distinct())).scalars())
    for uid in users:
        await generate_for(session, uid, now)
    await session.flush()
    late = (await session.execute(select(Reminder).where(Reminder.kind == "medicine", Reminder.status.in_(["pending", "later"]))
                                  )).scalars().all()
    missed_users = set()
    for r in late:
        start = clock.aware(r.snooze_until or r.due_at)
        if now - start >= timedelta(minutes=s.reminder_missed_minutes):
            r.status, missed_users = "missed", missed_users | {r.user_id}
    for uid in missed_users:
        last = (await session.execute(select(Reminder).where(Reminder.user_id == uid, Reminder.kind == "medicine",
                                                             Reminder.status.in_(["taken", "missed"]))
                                      .order_by(Reminder.due_at.desc()).limit(s.missed_doses_alert))).scalars().all()
        if len(last) == s.missed_doses_alert and all(x.status == "missed" for x in last) and not any(x.caregivers_notified for x in last):
            patient = await session.get(User, uid)
            if patient and patient.deleted_at is None:
                n = await notify.notify_missed_medicine(session, patient, [x.title for x in last])
                log.info("missed doses: %s caregivers told for user %s", n, uid)
            last[0].caregivers_notified = True
    await session.commit()
    return len(missed_users)


def view(r: Reminder) -> dict:
    return {"reminder_id": r.reminder_id, "kind": r.kind, "title": r.title, "due_at": clock.aware(r.due_at).isoformat(),
            "status": r.status, "actions": sorted(ACTIONS[r.kind])}


async def active(session: AsyncSession, user_id: int, now: datetime | None = None) -> list[dict]:
    """What the patient should see now (home screen cards): due and not answered, or snoozed and due again."""
    now = now or clock.now()
    rows = (await session.execute(select(Reminder).where(Reminder.user_id == user_id, Reminder.due_at <= now,
                                                         Reminder.status.in_(["pending", "later"]))
                                  .order_by(Reminder.due_at))).scalars().all()
    due = [r for r in rows if r.status == "pending" or (r.snooze_until and clock.aware(r.snooze_until) <= now)]
    # medicines first (the home screen shows two at a time), then "did you go?", appointments, the day's restrictions
    rank = {"medicine": 0, "attended": 1, "appointment": 2, "restriction": 3}
    return [view(r) for r in sorted(due, key=lambda r: (rank[r.kind], clock.aware(r.due_at)))]


async def respond(session: AsyncSession, user: User, reminder_id: int, action: str) -> Reminder:
    r = await session.get(Reminder, reminder_id, with_for_update=True)
    if r is None or r.user_id != user.user_id:
        raise LookupError("Reminder not found")
    if action not in ACTIONS[r.kind] or r.status not in ("pending", "later"):
        raise ValueError("This reminder cannot take that answer")
    now = clock.now()
    if action == "later":
        r.status, r.snooze_until = "later", now + timedelta(minutes=get_settings().reminder_snooze_minutes)
    else:
        r.status, r.responded_at = action, now
        if r.kind == "attended":
            a = await session.get(Appointment, r.ref_id)
            if a and a.user_id == user.user_id:
                a.attended = action == "yes"
    await session.commit()
    return r


async def today_log(session: AsyncSession, user_id: int, now: datetime | None = None) -> list[dict]:
    now = now or clock.now()
    tz = await tz_for(session, user_id)
    start = at_local(local_date(now, tz), "00:00", tz)
    rows = (await session.execute(select(Reminder).where(Reminder.user_id == user_id, Reminder.kind == "medicine",
                                                         Reminder.due_at >= start).order_by(Reminder.due_at))).scalars().all()
    return [view(r) for r in rows]


async def medicine_taken_today(session: AsyncSession, user_id: int, now: datetime | None = None) -> bool | None:
    """For the model: False if a dose was missed today, True if every dose due so far was taken, else None."""
    log_ = await today_log(session, user_id, now)
    if any(r["status"] == "missed" for r in log_):
        return False
    done = [r for r in log_ if r["status"] in ("taken", "missed")]
    return True if done and all(r["status"] == "taken" for r in log_) else None


async def appointment_attended(session: AsyncSession, user_id: int, now: datetime | None = None) -> bool | None:
    now = now or clock.now()
    a = (await session.execute(select(Appointment).where(Appointment.user_id == user_id, Appointment.attended.is_not(None),
                                                         Appointment.at >= now - timedelta(days=30))
                               .order_by(Appointment.at.desc()).limit(1))).scalar_one_or_none()
    return a.attended if a else None
