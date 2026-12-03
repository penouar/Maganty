from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from .models import ItemType


class _Email(BaseModel):
    @field_validator("email", check_fields=False)
    @classmethod
    def _lower(cls, v):
        return v.strip().lower() if isinstance(v, str) else v


class LoginIn(_Email):
    email: EmailStr
    password: str


class RegisterIn(_Email):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=6)
    phone: str = Field(min_length=3, max_length=32)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    user_id: int
    name: str


class SettingsIn(BaseModel):
    call_consent: bool | None = None
    language: str | None = Field(default=None, pattern="^(darija|ar|fr|en)$")
    share_location: bool | None = None
    share_medical_context: bool | None = None
    emergency_number: str | None = Field(default=None, max_length=32)


class CaregiverIn(_Email):
    name: str
    phone: str
    email: EmailStr


class PlanItemIn(BaseModel):
    item_type: ItemType
    item: str = Field(min_length=1, max_length=200)


class ReadingIn(BaseModel):
    heart_rate: int = Field(ge=20, le=250)
    oxygen: int = Field(ge=50, le=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    event: Literal["fall"] | None = None  # the watch detected a fall: start a check-in at once


class SimReadingIn(ReadingIn):
    fast_forward: bool = True  # skip the 30 s "sustained" wait for the demo


class AnswerIn(BaseModel):
    qa_id: int
    answer: str = Field(min_length=1, max_length=500)  # a choice value, typed text, or a voice transcript
    source: Literal["tap", "text", "voice"] = "tap"
    confidence: float | None = Field(default=None, ge=0, le=1)  # speech recogniser confidence


class SpeakingIn(BaseModel):
    active: bool


class ApproveIn(BaseModel):
    approve: bool


class MonitoringIn(BaseModel):
    paused: bool
