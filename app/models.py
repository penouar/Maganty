"""Data model. Follows the ERD from the System Design, plus a few additions that the
SRD / usability findings require (marked "ADDED")."""
import enum
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from . import clock
from .db import Base


def utcnow() -> datetime:
    return clock.now()


def _enum(e: type[enum.Enum], name: str):
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x])


class Role(str, enum.Enum):
    patient = "patient"
    caregiver = "caregiver"
    doctor = "doctor"  # ADDED (phase B)


class ItemType(str, enum.Enum):
    medicine = "medicine"
    restriction = "restriction"
    # ADDED (phase F): a richer health plan
    food_eat = "food_eat"
    food_avoid = "food_avoid"
    activity_avoid = "activity_avoid"


class Outcome(str, enum.Enum):
    false_alarm = "false_alarm"
    need_doctor = "need_doctor"
    notify_caregiver = "notify_caregiver"
    emergency = "emergency"


class StopReason(str, enum.Enum):
    decided = "decided"
    limit = "limit"
    no_answer = "no_answer"
    patient_stopped = "patient_stopped"


class AlertState(str, enum.Enum):
    """ADDED: where the check-in is right now (drives the persisted deadlines)."""
    asking = "asking"
    awaiting_approval = "awaiting_approval"  # live Yes/No for the caregiver alert
    cancel_window = "cancel_window"  # 10 s to cancel an emergency
    awaiting_caregiver = "awaiting_caregiver"  # up to 2 min for first confirmation
    calling = "calling"  # up to 3 call tries
    closed = "closed"


class Tool(str, enum.Enum):
    send_caregiver_alert = "send_caregiver_alert"
    place_call = "place_call"


class ActionStatus(str, enum.Enum):
    # ERD values: sent, declined, cancelled, failed.
    # ADDED (PRD + usability study): pending, delivered, seen, acknowledged.
    pending = "pending"
    sent = "sent"
    delivered = "delivered"
    seen = "seen"
    acknowledged = "acknowledged"
    declined = "declined"
    cancelled = "cancelled"
    failed = "failed"


class ApprovalMethod(str, enum.Enum):
    live_yes_no = "live_yes_no"
    setup_consent_cancel_window = "setup_consent_cancel_window"


class ApprovalDecision(str, enum.Enum):
    yes = "yes"
    no = "no"
    cancelled = "cancelled"


class ReplyKind(str, enum.Enum):
    seen = "seen"
    acknowledged = "acknowledged"
    on_my_way = "on_my_way"  # ADDED (phase F): the caregiver left to go to the patient


class User(Base):
    __tablename__ = "users"
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[Role] = mapped_column(_enum(Role, "role"))
    phone: Mapped[str] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(200), unique=True)  # ADDED (login)
    password_hash: Mapped[str | None] = mapped_column(String(200))  # ADDED (login)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # ADDED (phase B, accounts)
    language: Mapped[str] = mapped_column(String(10), default="darija", server_default="darija")
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # +1 = every token revoked
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onboarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # patient wizard finished
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # personal data erased
    # ADDED (phase C): reachability shown to the patient ("opened the app recently", "notifications off")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notif_permission: Mapped[str | None] = mapped_column(String(10))  # granted | denied | default (browser)
    # ADDED (phase D): caregiver quiet hours "HH:MM" - silence NON-emergency pop-ups only (emergencies always ring)
    quiet_start: Mapped[str | None] = mapped_column(String(5))
    quiet_end: Mapped[str | None] = mapped_column(String(5))

    setting: Mapped["PatientSetting | None"] = relationship(back_populates="patient", uselist=False)


class PatientSetting(Base):
    __tablename__ = "patient_settings"
    patient_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), primary_key=True)
    call_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_date: Mapped[date | None] = mapped_column(Date)
    # ADDED below
    language: Mapped[str] = mapped_column(String(10), default="darija")  # darija | fr | en
    share_location: Mapped[bool] = mapped_column(Boolean, default=True)
    share_medical_context: Mapped[bool] = mapped_column(Boolean, default=True)
    emergency_number: Mapped[str] = mapped_column(String(32), default="15")
    # ADDED (phase B): when the patient answered the call-consent question (yes OR no). None = never asked.
    consent_answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # ADDED (phase F): a separate emergency contact (e.g. a neighbour without the app), given to the emergency call
    emergency_contact_name: Mapped[str | None] = mapped_column(String(120))
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(32))
    # the patient's DEVICE offset from UTC in minutes (sent by the app): "08:00" means 08:00 on the patient's phone
    utc_offset_minutes: Mapped[int | None] = mapped_column(Integer)

    patient: Mapped[User] = relationship(back_populates="setting")


class LinkStatus(str, enum.Enum):
    """ADDED (phase C): invitation states. Only ACCEPTED links receive alerts or see any data."""
    pending = "pending"
    accepted = "accepted"
    declined = "declined"
    removed = "removed"


class CaregiverLink(Base):
    __tablename__ = "caregiver_links"
    __table_args__ = (UniqueConstraint("patient_id", "caregiver_id"),)
    link_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    # None while an invite link / code has not been used yet
    caregiver_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"), index=True)
    # ADDED (phase C): invitation + per-caregiver settings
    status: Mapped[str] = mapped_column(String(12), default=LinkStatus.pending.value, server_default="accepted")
    relationship_label: Mapped[str | None] = mapped_column("relationship", String(40))
    priority: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 0 = first
    share_location: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    share_medical_context: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    share_history: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    invite_code: Mapped[str | None] = mapped_column(String(12), unique=True)  # link / code / QR invitations
    invite_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    caregiver: Mapped["User | None"] = relationship(foreign_keys=[caregiver_id])


class DoctorLink(Base):
    """ADDED (phase C): a doctor asks for access, the patient approves. Doctors edit the medical plan and see the
    alert history; they never receive live alerts."""
    __tablename__ = "doctor_links"
    __table_args__ = (UniqueConstraint("patient_id", "doctor_id"),)
    link_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    status: Mapped[str] = mapped_column(String(12), default=LinkStatus.pending.value)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Reading(Base):
    __tablename__ = "readings"
    reading_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    heart_rate: Mapped[int] = mapped_column(Integer)
    oxygen: Mapped[int] = mapped_column(Integer)
    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    latitude: Mapped[float | None] = mapped_column(Float)  # ADDED (usability F07)
    longitude: Mapped[float | None] = mapped_column(Float)  # ADDED
    # ADDED (phase F): an implausible value waits for a re-measure; queued = sent late after being offline
    implausible: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    queued: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")


class MedicalPlan(Base):
    __tablename__ = "medical_plans"
    plan_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    item_type: Mapped[ItemType] = mapped_column(_enum(ItemType, "item_type"))
    item: Mapped[str] = mapped_column(String(200))
    # ADDED (phase F): dose and reminder times ("08:00,20:00", local time) for medicines; free notes
    dose: Mapped[str | None] = mapped_column(String(80))
    times: Mapped[str | None] = mapped_column(String(60))
    notes: Mapped[str | None] = mapped_column(String(200))


class Alert(Base):
    __tablename__ = "alerts"
    alert_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    trigger_reading_id: Mapped[int] = mapped_column(ForeignKey("readings.reading_id"))
    outcome: Mapped[Outcome | None] = mapped_column(_enum(Outcome, "outcome"))
    stop_reason: Mapped[StopReason | None] = mapped_column(_enum(StopReason, "stop_reason"))
    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # ADDED below
    state: Mapped[AlertState] = mapped_column(_enum(AlertState, "alert_state"), default=AlertState.asking)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    trigger_source: Mapped[str] = mapped_column(String(20), default="watch")  # watch | manual
    step_count: Mapped[int] = mapped_column(Integer, default=0)
    uncertain: Mapped[bool] = mapped_column(Boolean, default=False)
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str | None] = mapped_column(Text)  # why this outcome (internal / for caregivers)
    patient_message: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # ADDED (phase 2, voice): the 15 s no-answer countdown pauses only while the patient speaks, max 30 s per check-in
    speech_pause_used_ms: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    speaking_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_remaining_ms: Mapped[int | None] = mapped_column(Integer)  # countdown left when the pause started

    trigger_reading: Mapped[Reading] = relationship(foreign_keys=[trigger_reading_id])
    questions: Mapped[list["QuestionAnswer"]] = relationship(
        back_populates="alert", order_by="QuestionAnswer.qa_id", cascade="all, delete-orphan"
    )
    actions: Mapped[list["Action"]] = relationship(
        back_populates="alert", order_by="Action.action_id", cascade="all, delete-orphan"
    )
    patient: Mapped[User] = relationship(foreign_keys=[user_id])


class QuestionAnswer(Base):
    __tablename__ = "question_answers"
    qa_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.alert_id"), index=True)
    question: Mapped[str] = mapped_column(String(500))
    answer: Mapped[str | None] = mapped_column(String(500))
    # ADDED
    key: Mapped[str] = mapped_column(String(60), default="free")
    choices: Mapped[str | None] = mapped_column(Text)  # JSON list of {value,label}
    # ADDED (phase 2): how it was answered. The transcript is text only - audio is never stored.
    answer_source: Mapped[str | None] = mapped_column(String(10))  # tap | text | voice
    transcript: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    alert: Mapped[Alert] = relationship(back_populates="questions")


class Action(Base):
    __tablename__ = "actions"
    action_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.alert_id"), index=True)
    tool: Mapped[Tool] = mapped_column(_enum(Tool, "tool"))
    status: Mapped[ActionStatus] = mapped_column(_enum(ActionStatus, "action_status"), default=ActionStatus.pending)
    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # ADDED
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    detail: Mapped[str | None] = mapped_column(Text)

    alert: Mapped[Alert] = relationship(back_populates="actions")
    approval: Mapped["Approval | None"] = relationship(back_populates="action", uselist=False)
    replies: Mapped[list["CaregiverReply"]] = relationship(back_populates="action")
    notifications: Mapped[list["Notification"]] = relationship(back_populates="action")


class Approval(Base):
    __tablename__ = "approvals"
    approval_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    action_id: Mapped[int] = mapped_column(ForeignKey("actions.action_id"), unique=True)
    method: Mapped[ApprovalMethod] = mapped_column(_enum(ApprovalMethod, "approval_method"))
    decision: Mapped[ApprovalDecision] = mapped_column(_enum(ApprovalDecision, "approval_decision"))
    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    action: Mapped[Action] = relationship(back_populates="approval")


class CaregiverReply(Base):
    __tablename__ = "caregiver_replies"
    reply_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    action_id: Mapped[int] = mapped_column(ForeignKey("actions.action_id"), index=True)
    caregiver_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    kind: Mapped[ReplyKind] = mapped_column(_enum(ReplyKind, "reply_kind"), default=ReplyKind.acknowledged)  # ADDED

    action: Mapped[Action] = relationship(back_populates="replies")


class Notification(Base):
    """In-app notification inbox: one row per recipient (replaces SMS).
    Status honesty (PRD, feedback report): every timestamp below is set only when the recipient's app
    confirms it. delivered_at = the app received it (it sent an ack), seen_at = the details were opened,
    acknowledged_at = "I received this". A missing timestamp means "not confirmed", never "probably fine"."""
    __tablename__ = "notifications"
    notification_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)  # the recipient
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("alerts.alert_id"), index=True)
    action_id: Mapped[int | None] = mapped_column(ForeignKey("actions.action_id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))  # caregiver_alert | emergency_alert | call_failed
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    data: Mapped[str | None] = mapped_column(Text)  # JSON so each app can show it in its own language
    priority: Mapped[str] = mapped_column(String(20), default="normal")  # normal | emergency
    channel: Mapped[str] = mapped_column(String(20), default="in_app")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    action: Mapped["Action | None"] = relationship(back_populates="notifications")


class MonitoringPause(Base):
    """ADDED: the patient paused monitoring. New readings are still stored but start no check-in.
    'I don't feel well' and the emergency button keep working."""
    __tablename__ = "monitoring_pauses"
    patient_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), primary_key=True)
    paused_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ModelCall(Base):
    """ADDED (phase 3): audit log of every AI model call - what was sent (minimum data), what came back,
    whether it passed validation, and how long it took (PRD: recommendation within 5 s)."""
    __tablename__ = "model_calls"
    model_call_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("alerts.alert_id"), index=True)
    step: Mapped[int] = mapped_column(Integer, default=1)  # 1 = first question, ...
    attempt: Mapped[int] = mapped_column(Integer, default=1)  # 2 = the single retry
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(60))
    request: Mapped[str | None] = mapped_column(Text)
    response: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str | None] = mapped_column(String(20))  # question | decision (when valid)
    valid: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(String(300))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    stop_reason: Mapped[str | None] = mapped_column(String(40))
    served_model: Mapped[str | None] = mapped_column(String(60))  # the model that actually answered (refusal fallback)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RefreshToken(Base):
    """ADDED (phase B): refresh tokens. Only a SHA-256 hash is stored. Every use rotates the token; a rotated
    token used again (outside a short grace period) means it was stolen, so the whole family is revoked."""
    __tablename__ = "refresh_tokens"
    token_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    family: Mapped[str] = mapped_column(String(32), index=True)  # one sign-in = one family
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasswordReset(Base):
    """ADDED (phase B): one-time password-reset tokens (hash only), valid 30 minutes."""
    __tablename__ = "password_resets"
    reset_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AlertFeedback(Base):
    """ADDED (phase D): the patient says "this was wrong" (or right) about a finished alert - for review, never
    used to change a decision automatically."""
    __tablename__ = "alert_feedback"
    feedback_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.alert_id"), index=True, unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    verdict: Mapped[str] = mapped_column(String(10))  # wrong | right
    comment: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AccessLog(Base):
    """ADDED (phase D/F): who looked at a patient's data ("who saw my data"). Written when a caregiver opens an alert
    or the history, and when a doctor opens the record, the history or changes the plan."""
    __tablename__ = "access_log"
    log_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    viewer_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    what: Mapped[str] = mapped_column(String(40))  # alert_details | history | record | plan_change
    alert_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Appointment(Base):
    """ADDED (phase F): a medical appointment (added by the patient or an approved doctor)."""
    __tablename__ = "appointments"
    appointment_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    place: Mapped[str | None] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(String(200))
    attended: Mapped[bool | None] = mapped_column(Boolean)  # asked after the appointment


class Reminder(Base):
    """ADDED (phase F): one reminder shown to the patient - a medicine dose (Taken / Later; missed after a while),
    a restriction of the day, an appointment, or "did you go to your appointment?"."""
    __tablename__ = "reminders"
    __table_args__ = (UniqueConstraint("user_id", "kind", "ref_id", "due_at"),)
    reminder_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # medicine | restriction | appointment | attended
    ref_id: Mapped[int] = mapped_column(Integer)  # plan_id or appointment_id
    title: Mapped[str] = mapped_column(String(200))  # snapshot (the plan item may change later)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending|later|taken|missed|seen|yes|no
    snooze_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    caregivers_notified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
