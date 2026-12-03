"""Rules check - no AI (System Design: "Rules check (no AI)", SRD FR1)."""
from datetime import datetime, timedelta

from . import clock
from .config import Settings
from .models import Reading


def is_abnormal_value(hr: int, spo2: int, s: Settings) -> bool:
    return hr > s.hr_high or hr < s.hr_low or spo2 < s.spo2_low


def reading_reason(hr: int, spo2: int, s: Settings) -> str | None:
    if spo2 < s.spo2_low:
        return f"oxygen {spo2}% (below {s.spo2_low}%)"
    if hr > s.hr_high:
        return f"heart rate {hr} bpm (above {s.hr_high})"
    if hr < s.hr_low:
        return f"heart rate {hr} bpm (below {s.hr_low})"
    return None


def implausible(hr: int, spo2: int, previous: Reading | None, at: datetime, s: Settings) -> bool:
    """Phase F: a value the watch probably mis-measured (loose strap, movement). PENDING CLINICAL REVIEW: the limits
    are placeholders. It is measured again; a second odd reading starts the check-in anyway (never ignored twice)."""
    if hr < s.implausible_hr_low or hr > s.implausible_hr_high or spo2 < s.implausible_spo2:
        return True
    if previous is not None and abs((at - clock.aware(previous.time)).total_seconds()) < 15:
        return abs(hr - previous.heart_rate) > s.implausible_jump_bpm
    return False


def should_trigger(recent: list[Reading], latest: Reading, now: datetime, s: Settings) -> bool:
    """FR1: SpO2 below threshold triggers immediately; heart rate must stay out of
    range for `hr_sustain_seconds`. `recent` = the patient's recent readings, oldest first,
    including `latest`."""
    if latest.oxygen < s.spo2_low:
        return True
    hr_bad = lambda r: r.heart_rate > s.hr_high or r.heart_rate < s.hr_low
    if not hr_bad(latest):
        return False
    # walk back while readings are consecutively abnormal
    start = clock.aware(latest.time)
    for r in reversed(recent[:-1]):
        if not hr_bad(r):
            break
        start = clock.aware(r.time)
    return (clock.aware(latest.time) - start) >= timedelta(seconds=s.hr_sustain_seconds)
