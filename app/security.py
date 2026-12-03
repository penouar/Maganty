"""Passwords, tokens, rate limits and role checks.

Access token: JWT, 15 minutes, sent as a Bearer header, carries the user's token_version (bumping it revokes
every token at once: password change, "sign out everywhere", account deletion).
Refresh token: random, 30 days, httpOnly cookie, stored as a SHA-256 hash, rotated on every use."""
import hashlib
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .db import get_session
from .models import RefreshToken, Role, User

_bearer = HTTPBearer(auto_error=False)
REFRESH_COOKIE = "maganty_refresh"
REFRESH_PATH = "/api/auth"


def real_now() -> datetime:
    """Wall-clock time. Security deadlines never follow the demo clock (skip-waiting must not expire sessions)."""
    return datetime.now(timezone.utc)


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------------ passwords
PASSWORD_MIN = 10
PASSWORD_MAX_BYTES = 72  # bcrypt only uses the first 72 bytes: refuse longer instead of silently truncating


def password_problem(pw: str) -> str | None:
    """The password rule (shown to users in the app as well): 10+ characters, a letter and a number."""
    if len(pw) < PASSWORD_MIN:
        return f"Password must be at least {PASSWORD_MIN} characters"
    if len(pw.encode()) > PASSWORD_MAX_BYTES:
        return "Password is too long"
    if not re.search(r"[^\W\d_]", pw) or not re.search(r"\d", pw):
        return "Password must contain a letter and a number"
    return None


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=get_settings().bcrypt_rounds)).decode()


def verify_password(pw: str, hashed: str | None) -> bool:
    if not hashed or len(pw.encode()) > PASSWORD_MAX_BYTES:
        return False
    return bcrypt.checkpw(pw.encode(), hashed.encode())


_DUMMY_HASH: str | None = None


def burn_password_check(pw: str) -> None:
    """Same bcrypt cost for unknown emails, so response time does not reveal which emails exist."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("not-a-real-password-0")
    verify_password(pw[:PASSWORD_MAX_BYTES], _DUMMY_HASH)


# ------------------------------------------------------------------ access tokens
def _encode(payload: dict, minutes: float) -> str:
    s = get_settings()
    payload = {**payload, "exp": real_now() + timedelta(minutes=minutes)}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def make_token(user: User) -> str:
    return _encode({"sub": str(user.user_id), "role": user.role.value, "kind": "access", "tv": user.token_version},
                   get_settings().access_minutes)


def make_stream_ticket(user: User) -> str:
    """60-second ticket that only opens the notification stream (EventSource cannot send headers, and URLs end up
    in access logs - so the real access token must never be in the URL)."""
    return _encode({"sub": str(user.user_id), "role": user.role.value, "kind": "stream", "tv": user.token_version}, 1)


def decode(token: str) -> dict:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])


async def user_from_token(token: str | None, session: AsyncSession, kind: str = "access") -> User:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        data = decode(token)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    if data.get("kind") != kind:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    user = await session.get(User, int(data["sub"]))
    if not user or user.deleted_at is not None or data.get("tv", 0) != user.token_version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session ended")
    return user


async def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                       session: AsyncSession = Depends(get_session)) -> User:
    user = await user_from_token(creds.credentials if creds else None, session)
    # "opened the app recently" (shown to the patient as caregiver reachability); at most one write a minute
    now = real_now()
    if user.last_seen_at is None or (now - _aware(user.last_seen_at)).total_seconds() > 60:
        user.last_seen_at = now
        await session.commit()
    return user


async def current_patient(user: User = Depends(current_user)) -> User:
    if user.role != Role.patient:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Patients only")
    return user


async def current_caregiver(user: User = Depends(current_user)) -> User:
    if user.role != Role.caregiver:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Caregivers only")
    return user


async def current_doctor(user: User = Depends(current_user)) -> User:
    if user.role != Role.doctor:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Doctors only")
    return user


# ------------------------------------------------------------------ refresh tokens
def token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


async def issue_refresh(session: AsyncSession, user: User, family: str | None = None) -> str:
    raw = secrets.token_urlsafe(32)
    session.add(RefreshToken(user_id=user.user_id, token_hash=token_hash(raw), family=family or secrets.token_hex(16),
                             created_at=real_now(), expires_at=real_now() + timedelta(days=get_settings().refresh_days)))
    await session.flush()
    return raw


async def revoke_family(session: AsyncSession, family: str) -> None:
    await session.execute(update(RefreshToken).where(RefreshToken.family == family, RefreshToken.revoked_at.is_(None))
                          .values(revoked_at=real_now()))


async def revoke_all(session: AsyncSession, user_id: int) -> None:
    await session.execute(update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
                          .values(revoked_at=real_now()))


async def rotate_refresh(session: AsyncSession, raw: str | None) -> tuple[User, str]:
    """Use a refresh token: returns the user and a NEW refresh token (the old one stops working).
    Reuse of an already-rotated token: within a few seconds it is two tabs racing (allowed, the family goes on);
    later it means a copy was stolen, so the whole sign-in is revoked."""
    if not raw:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    row = (await session.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash(raw))
                                 .with_for_update())).scalar_one_or_none()
    now = real_now()
    if row is None or row.revoked_at is not None or _aware(row.expires_at) <= now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session ended")
    if row.rotated_at is not None:
        if (now - _aware(row.rotated_at)).total_seconds() > get_settings().refresh_reuse_grace_seconds:
            await revoke_family(session, row.family)
            await session.commit()
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session ended")
    else:
        row.rotated_at = now
    user = await session.get(User, row.user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session ended")
    new = await issue_refresh(session, user, row.family)
    return user, new


# ------------------------------------------------------------------ rate limits (in memory, per process)
class RateLimiter:
    """Sliding window. In memory: with several processes each has its own counts (documented limitation);
    the per-account lockout is in the database and holds across processes."""

    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)

    def hit(self, key: str, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] > window_seconds:
            q.popleft()
        if len(q) >= limit:
            retry = int(window_seconds - (now - q[0])) + 1
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Try again later.",
                                headers={"Retry-After": str(retry)})
        q.append(now)

    def reset(self) -> None:
        self._hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    # uvicorn runs with --proxy-headers, so this is the real client behind Render's proxy
    return request.client.host if request.client else "unknown"
