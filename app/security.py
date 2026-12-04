from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .db import get_session
from .models import Role, User

_bearer = HTTPBearer(auto_error=False)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=get_settings().bcrypt_rounds)).decode()


def verify_password(pw: str, hashed: str | None) -> bool:
    return bool(hashed) and bcrypt.checkpw(pw.encode(), hashed.encode())


def _encode(payload: dict, minutes: int) -> str:
    s = get_settings()
    payload = {**payload, "exp": datetime.now(timezone.utc) + timedelta(minutes=minutes)}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def make_token(user: User) -> str:
    return _encode({"sub": str(user.user_id), "role": user.role.value, "kind": "access"}, get_settings().jwt_minutes)


def make_link_token(caregiver_id: int, action_id: int) -> str:
    """Magic link inside the caregiver SMS: lets one caregiver open one alert without a password."""
    return _encode({"sub": str(caregiver_id), "role": "caregiver", "kind": "link", "action": action_id}, 60 * 24)


def decode(token: str) -> dict:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])


async def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                       session: AsyncSession = Depends(get_session)) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        data = decode(creds.credentials)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = await session.get(User, int(data["sub"]))
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown user")
    return user


async def current_patient(user: User = Depends(current_user)) -> User:
    if user.role != Role.patient:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Patients only")
    return user


async def current_caregiver(user: User = Depends(current_user)) -> User:
    if user.role != Role.caregiver:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Caregivers only")
    return user


async def token_claims(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        return decode(creds.credentials)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
