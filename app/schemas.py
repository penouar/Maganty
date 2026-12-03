from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from .models import ItemType


class _Email(BaseModel):
    @field_validator("email", check_fields=False)
    @classmethod
    def _lower(cls, v):
        return v.strip().lower() if isinstance(v, str) else v


LANG_PATTERN = "^(darija|ar|fr|en)$"
PHONE_PATTERN = r"^\+?[0-9][0-9 ().-]{5,30}$"


def _password_ok(v: str) -> str:
    from .security import password_problem
    problem = password_problem(v)
    if problem:
        raise ValueError(problem)
    return v


class LoginIn(_Email):
    email: EmailStr
    password: str = Field(max_length=200)


class RegisterIn(_Email):
    role: Literal["patient", "caregiver", "doctor"] = "patient"
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str
    phone: str = Field(pattern=PHONE_PATTERN)
    language: str = Field(default="darija", pattern=LANG_PATTERN)
    accept_terms: bool = False  # terms + privacy notice + "prototype, not a medical device"

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Name is required")
        return v

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str) -> str:
        return _password_ok(v)

    @field_validator("accept_terms")
    @classmethod
    def _terms(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must accept the terms and the privacy notice")
        return v


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    user_id: int
    name: str
    language: str = "darija"
    onboarded: bool = True


class DemoLoginIn(_Email):
    email: EmailStr


class ForgotIn(_Email):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _pw(cls, v: str) -> str:
        return _password_ok(v)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _pw(cls, v: str) -> str:
        return _password_ok(v)


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=200)


class ProfileIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, pattern=PHONE_PATTERN)
    language: str | None = Field(default=None, pattern=LANG_PATTERN)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = " ".join(v.split())
        if not v:
            raise ValueError("Name is required")
        return v


class SettingsIn(BaseModel):
    call_consent: bool | None = None
    language: str | None = Field(default=None, pattern=LANG_PATTERN)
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
