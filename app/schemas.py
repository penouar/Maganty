from datetime import datetime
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
    invite_code: str | None = Field(default=None, max_length=20)  # register from an invite link = accept it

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


HHMM = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"


class ProfileIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    # caregiver quiet hours (NON-emergency pop-ups only); "" clears them
    quiet_start: str | None = Field(default=None, pattern=HHMM + "|^$")
    quiet_end: str | None = Field(default=None, pattern=HHMM + "|^$")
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
    emergency_contact_name: str | None = Field(default=None, max_length=120)
    emergency_contact_phone: str | None = Field(default=None, max_length=32)
    utc_offset_minutes: int | None = Field(default=None, ge=-840, le=840)  # the app reports its device offset


RELATIONSHIPS = ("child", "spouse", "parent", "sibling", "grandchild", "friend", "neighbour", "other")
Relationship = Literal["child", "spouse", "parent", "sibling", "grandchild", "friend", "neighbour", "other"]


class InviteIn(BaseModel):
    """Invite a REGISTERED caregiver by their email or phone number."""
    contact: str = Field(min_length=3, max_length=200)
    relationship: Relationship | None = None


class CodeInviteIn(BaseModel):
    relationship: Relationship | None = None


class LinkUpdateIn(BaseModel):
    relationship: Relationship | None = None
    share_location: bool | None = None
    share_medical_context: bool | None = None
    share_history: bool | None = None


class OrderIn(BaseModel):
    link_ids: list[int] = Field(min_length=1, max_length=20)


class DoctorRequestIn(BaseModel):
    """A doctor asks a patient (by email or phone) for access."""
    contact: str = Field(min_length=3, max_length=200)


class PlanItemIn(BaseModel):
    item_type: ItemType
    item: str = Field(min_length=1, max_length=200)
    dose: str | None = Field(default=None, max_length=80)
    times: list[str] = Field(default_factory=list, max_length=6)  # medicine reminder times, local "HH:MM"
    notes: str | None = Field(default=None, max_length=200)

    @field_validator("times")
    @classmethod
    def _times(cls, v: list[str]) -> list[str]:
        import re
        for t in v:
            if not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", t):
                raise ValueError("times must be HH:MM")
        return sorted(set(v))


class AppointmentIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    at: datetime
    place: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=200)


class ReminderIn(BaseModel):
    action: Literal["taken", "later", "seen", "yes", "no"]


class ReadingIn(BaseModel):
    heart_rate: int = Field(ge=20, le=250)
    oxygen: int = Field(ge=50, le=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    event: Literal["fall"] | None = None  # the watch detected a fall: start a check-in at once
    measured_at: datetime | None = None  # phase F: kept on the phone while offline, sent later (original time)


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


class FeedbackIn(BaseModel):
    verdict: Literal["wrong", "right"]
    comment: str | None = Field(default=None, max_length=500)


class MonitoringIn(BaseModel):
    paused: bool
