from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..models import PatientSetting, Role, User
from ..schemas import LoginIn, RegisterIn, TokenOut
from ..security import current_user, hash_password, make_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=201)
async def register_patient(body: RegisterIn, session: AsyncSession = Depends(get_session)):
    """Patients register themselves. Caregivers are added by the patient at setup."""
    if (await session.execute(select(User).where(User.email == body.email))).scalar_one_or_none():
        raise HTTPException(409, "Email already registered")
    u = User(name=body.name, email=body.email, phone=body.phone, role=Role.patient, password_hash=hash_password(body.password))
    session.add(u)
    await session.flush()
    session.add(PatientSetting(patient_id=u.user_id))
    await session.commit()
    return TokenOut(access_token=make_token(u), role=u.role.value, user_id=u.user_id, name=u.name)


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, session: AsyncSession = Depends(get_session)):
    u = (await session.execute(select(User).where(User.email == body.email))).scalar_one_or_none()
    if not u or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return TokenOut(access_token=make_token(u), role=u.role.value, user_id=u.user_id, name=u.name)


@router.get("/me")
async def me(u: User = Depends(current_user)):
    return {"user_id": u.user_id, "name": u.name, "role": u.role.value, "phone": u.phone, "email": u.email}
