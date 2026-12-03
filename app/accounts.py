"""Account deletion: "delete my account and data" (Phase B).

A patient's health data is deleted: readings, alerts (with questions, actions, approvals, replies, notifications
and AI logs), medical plan, settings, caregiver links. For every role the user row itself becomes a tombstone
with no personal data (name, email, phone, password erased): a caregiver's replies and delivery records on other
patients' alerts stay in those patients' history as "Deleted user", and the email can be registered again."""
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import (
    AccessLog, Action, Alert, AlertFeedback, Appointment, Approval, Reminder, CaregiverLink, CaregiverReply, DoctorLink, MedicalPlan, ModelCall, MonitoringPause, Notification,
    PasswordReset, PatientSetting, QuestionAnswer, Reading, RefreshToken, Role, User,
)
from .security import real_now

DELETED_NAME = "Deleted user"


async def erase_user(session: AsyncSession, user: User) -> None:
    uid = user.user_id
    if user.role == Role.patient:
        alert_ids = select(Alert.alert_id).where(Alert.user_id == uid).scalar_subquery()
        action_ids = select(Action.action_id).where(Action.alert_id.in_(alert_ids)).scalar_subquery()
        await session.execute(delete(ModelCall).where(ModelCall.alert_id.in_(alert_ids)))
        await session.execute(delete(Notification).where(or_(Notification.alert_id.in_(alert_ids),
                                                             Notification.action_id.in_(action_ids))))
        await session.execute(delete(CaregiverReply).where(CaregiverReply.action_id.in_(action_ids)))
        await session.execute(delete(Approval).where(Approval.action_id.in_(action_ids)))
        await session.execute(delete(Action).where(Action.action_id.in_(action_ids)))
        await session.execute(delete(QuestionAnswer).where(QuestionAnswer.alert_id.in_(alert_ids)))
        await session.execute(delete(AlertFeedback).where(AlertFeedback.alert_id.in_(alert_ids)))
        await session.execute(delete(AccessLog).where(AccessLog.patient_id == uid))
        await session.execute(delete(Alert).where(Alert.user_id == uid))
        for model, col in ((Reading, Reading.user_id), (MedicalPlan, MedicalPlan.user_id),
                           (Reminder, Reminder.user_id), (Appointment, Appointment.user_id),
                           (MonitoringPause, MonitoringPause.patient_id), (PatientSetting, PatientSetting.patient_id)):
            await session.execute(delete(model).where(col == uid))
    await session.execute(delete(CaregiverLink).where(or_(CaregiverLink.patient_id == uid,
                                                          CaregiverLink.caregiver_id == uid)))
    await session.execute(delete(DoctorLink).where(or_(DoctorLink.patient_id == uid, DoctorLink.doctor_id == uid)))
    # A caregiver's notifications about a patient's alert are that PATIENT's delivery record (status honesty):
    # they stay, attached to the "Deleted user" row. (A patient's own alerts and their notifications went above.)
    await session.execute(delete(RefreshToken).where(RefreshToken.user_id == uid))
    await session.execute(delete(PasswordReset).where(PasswordReset.user_id == uid))
    user.name, user.email, user.phone, user.password_hash = DELETED_NAME, None, "", None
    user.deleted_at = real_now()
    user.token_version += 1
    user.failed_logins, user.locked_until, user.terms_accepted_at = 0, None, None
