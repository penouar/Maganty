"""phase F: the patient's device UTC offset (reminder times are the times on the patient's phone)

Revision ID: 0009_device_offset
Revises: 0008_health
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa


revision = '0009_device_offset'
down_revision = '0008_health'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('patient_settings') as b:
        b.add_column(sa.Column('utc_offset_minutes', sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('patient_settings') as b:
        b.drop_column('utc_offset_minutes')
