"""Personal baseline (PRD: "comparing readings with the user's personal baseline").
PENDING CLINICAL REVIEW: the window, the minimum number of readings and the use of the median are placeholders.
The SRD fixed thresholds (rules.py) stay the hard limits; the baseline is extra context for the AI only."""
from datetime import timedelta
from statistics import median

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import clock
from .config import get_settings
from .models import Reading


async def personal_baseline(session: AsyncSession, user_id: int) -> dict | None:
    """Median of the patient's in-range readings over the last N days, excluding the last 10 minutes
    (the current episode). None until there are enough readings."""
    s, now = get_settings(), clock.now()
    rows = (await session.execute(select(Reading.heart_rate, Reading.oxygen).where(
        Reading.user_id == user_id,
        Reading.time >= now - timedelta(days=s.baseline_days), Reading.implausible.is_(False),
        Reading.time < now - timedelta(minutes=10)))).all()
    normal = [(hr, ox) for hr, ox in rows if s.hr_low <= hr <= s.hr_high and ox >= s.spo2_low]
    if len(normal) < s.baseline_min_readings:
        return None
    return {"heart_rate": round(median(hr for hr, _ in normal)), "oxygen": round(median(ox for _, ox in normal)),
            "readings": len(normal), "days": s.baseline_days}
