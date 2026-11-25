"""Single time source so tests can fast-forward the deadlines (15 s, 10 s, 2 min...)."""
from datetime import datetime, timedelta, timezone

_offset = timedelta(0)


def now() -> datetime:
    return datetime.now(timezone.utc) + _offset


def advance(seconds: float) -> None:
    global _offset
    _offset += timedelta(seconds=seconds)


def reset() -> None:
    global _offset
    _offset = timedelta(0)


def not_before(dt: datetime | None) -> None:
    """After a restart the in-memory demo offset is lost, but the database may hold times that were
    fast-forwarded. Move the clock so 'now' is never earlier than the latest stored time."""
    global _offset
    dt = aware(dt)
    if dt is not None and dt > now():
        _offset += dt - now() + timedelta(seconds=1)


def aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; Postgres returns aware ones. Normalise."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt
