"""phase F: richer plan, appointments, reminders, re-measure / offline readings, emergency contact, "on my way"

Revision ID: 0008_health
Revises: 0007_navigation
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa


revision = '0008_health'
down_revision = '0007_navigation'
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":  # new enum values (not used in this migration)
        for v in ("food_eat", "food_avoid", "activity_avoid"):
            op.execute(f"ALTER TYPE item_type ADD VALUE IF NOT EXISTS '{v}'")
        op.execute("ALTER TYPE reply_kind ADD VALUE IF NOT EXISTS 'on_my_way'")
    else:  # SQLite stores enums as VARCHAR sized to the longest value: "activity_avoid" needs a wider column
        with op.batch_alter_table('medical_plans') as b:
            b.alter_column('item_type', existing_type=sa.Enum('medicine', 'restriction', name='item_type'),
                           type_=sa.Enum('medicine', 'restriction', 'food_eat', 'food_avoid', 'activity_avoid', name='item_type'),
                           existing_nullable=False)
    with op.batch_alter_table('medical_plans') as b:
        b.add_column(sa.Column('dose', sa.String(length=80), nullable=True))
        b.add_column(sa.Column('times', sa.String(length=60), nullable=True))
        b.add_column(sa.Column('notes', sa.String(length=200), nullable=True))
    with op.batch_alter_table('readings') as b:
        b.add_column(sa.Column('implausible', sa.Boolean(), server_default=sa.false(), nullable=False))
        b.add_column(sa.Column('queued', sa.Boolean(), server_default=sa.false(), nullable=False))
    with op.batch_alter_table('patient_settings') as b:
        b.add_column(sa.Column('emergency_contact_name', sa.String(length=120), nullable=True))
        b.add_column(sa.Column('emergency_contact_phone', sa.String(length=32), nullable=True))
    op.create_table('appointments',
        sa.Column('appointment_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=120), nullable=False),
        sa.Column('at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('place', sa.String(length=120), nullable=True),
        sa.Column('notes', sa.String(length=200), nullable=True),
        sa.Column('attended', sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.user_id']),
        sa.PrimaryKeyConstraint('appointment_id'),
    )
    op.create_index('ix_appointments_user_id', 'appointments', ['user_id'])
    op.create_table('reminders',
        sa.Column('reminder_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('ref_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('due_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('snooze_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('caregivers_notified', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.user_id']),
        sa.PrimaryKeyConstraint('reminder_id'),
        sa.UniqueConstraint('user_id', 'kind', 'ref_id', 'due_at'),
    )
    op.create_index('ix_reminders_user_id', 'reminders', ['user_id'])
    op.create_index('ix_reminders_due_at', 'reminders', ['due_at'])


def downgrade() -> None:
    op.drop_index('ix_reminders_due_at', table_name='reminders')
    op.drop_index('ix_reminders_user_id', table_name='reminders')
    op.drop_table('reminders')
    op.drop_index('ix_appointments_user_id', table_name='appointments')
    op.drop_table('appointments')
    with op.batch_alter_table('patient_settings') as b:
        b.drop_column('emergency_contact_phone')
        b.drop_column('emergency_contact_name')
    with op.batch_alter_table('readings') as b:
        b.drop_column('queued')
        b.drop_column('implausible')
    with op.batch_alter_table('medical_plans') as b:
        b.drop_column('notes')
        b.drop_column('times')
        b.drop_column('dose')
