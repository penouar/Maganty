"""phase D: alert feedback, access log ("who saw my data"), caregiver quiet hours

Revision ID: 0007_navigation
Revises: 0006_invitations
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa


revision = '0007_navigation'
down_revision = '0006_invitations'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('users') as b:
        b.add_column(sa.Column('quiet_start', sa.String(length=5), nullable=True))
        b.add_column(sa.Column('quiet_end', sa.String(length=5), nullable=True))
    op.create_table('alert_feedback',
        sa.Column('feedback_id', sa.Integer(), nullable=False),
        sa.Column('alert_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('verdict', sa.String(length=10), nullable=False),
        sa.Column('comment', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['alert_id'], ['alerts.alert_id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.user_id']),
        sa.PrimaryKeyConstraint('feedback_id'),
    )
    op.create_index('ix_alert_feedback_alert_id', 'alert_feedback', ['alert_id'], unique=True)
    op.create_table('access_log',
        sa.Column('log_id', sa.Integer(), nullable=False),
        sa.Column('patient_id', sa.Integer(), nullable=False),
        sa.Column('viewer_id', sa.Integer(), nullable=False),
        sa.Column('what', sa.String(length=40), nullable=False),
        sa.Column('alert_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['patient_id'], ['users.user_id']),
        sa.ForeignKeyConstraint(['viewer_id'], ['users.user_id']),
        sa.PrimaryKeyConstraint('log_id'),
    )
    op.create_index('ix_access_log_patient_id', 'access_log', ['patient_id'])


def downgrade() -> None:
    op.drop_index('ix_access_log_patient_id', table_name='access_log')
    op.drop_table('access_log')
    op.drop_index('ix_alert_feedback_alert_id', table_name='alert_feedback')
    op.drop_table('alert_feedback')
    with op.batch_alter_table('users') as b:
        b.drop_column('quiet_end')
        b.drop_column('quiet_start')
