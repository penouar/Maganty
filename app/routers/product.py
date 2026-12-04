"""Product endpoints: account profile, reading history and public capabilities."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from ..config import get_settings
from ..db import get_session
from ..models import Reading, User
from ..security import current_patient, current_user
from ..views import reading_view

router = APIRouter(tags=['product'])

class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=3, max_length=32)

@router.get('/app/config')
async def capabilities():
    s = get_settings()
    return {'simulated': s.simulate_providers, 'assessment_mode': s.model_provider if s.model_provider == 'anthropic' and s.anthropic_api_key else 'mock',
            'demo_accounts': s.seed_demo_data, 'max_questions': s.max_questions}

@router.put('/me/profile')
async def profile(body: ProfileIn, u: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    u.name, u.phone = body.name.strip(), body.phone.strip()
    await session.commit()
    return {'name': u.name, 'phone': u.phone, 'email': u.email, 'role': u.role.value, 'user_id': u.user_id}

@router.get('/readings/history')
async def readings(u: User = Depends(current_patient), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(Reading).where(Reading.user_id == u.user_id)
                                  .order_by(Reading.time.desc()).limit(100))).scalars().all()
    return [reading_view(r) for r in rows]
