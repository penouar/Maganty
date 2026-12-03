"""phase C: caregiver invitations, per-caregiver sharing, doctor links, reachability

Revision ID: 0006_invitations
Revises: 0005_accounts
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa


revision = '0006_invitations'
down_revision = '0005_accounts'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('caregiver_links') as b:
        b.alter_column('caregiver_id', existing_type=sa.Integer(), nullable=True)
        # existing links keep working (accepted); see below for caregivers who never registered
        b.add_column(sa.Column('status', sa.String(length=12), server_default='accepted', nullable=False))
        b.add_column(sa.Column('relationship', sa.String(length=40), nullable=True))
        b.add_column(sa.Column('priority', sa.Integer(), server_default='0', nullable=False))
        b.add_column(sa.Column('share_location', sa.Boolean(), server_default=sa.true(), nullable=False))
        b.add_column(sa.Column('share_medical_context', sa.Boolean(), server_default=sa.true(), nullable=False))
        b.add_column(sa.Column('share_history', sa.Boolean(), server_default=sa.false(), nullable=False))
        b.add_column(sa.Column('invite_code', sa.String(length=12), nullable=True))
        b.add_column(sa.Column('invite_expires_at', sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column('created_at', sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True))
        b.create_unique_constraint('uq_caregiver_links_invite_code', ['invite_code'])
    # a caregiver a patient typed in before Phase C and who never registered has not agreed to anything: pending
    op.execute("UPDATE caregiver_links SET status = 'pending' WHERE caregiver_id IN "
               "(SELECT user_id FROM users WHERE password_hash IS NULL)")
    with op.batch_alter_table('users') as b:
        b.add_column(sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column('notif_permission', sa.String(length=10), nullable=True))
    op.create_table('doctor_links',
        sa.Column('link_id', sa.Integer(), nullable=False),
        sa.Column('patient_id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['doctor_id'], ['users.user_id']),
        sa.ForeignKeyConstraint(['patient_id'], ['users.user_id']),
        sa.PrimaryKeyConstraint('link_id'),
        sa.UniqueConstraint('patient_id', 'doctor_id'),
    )
    op.create_index('ix_doctor_links_patient_id', 'doctor_links', ['patient_id'])
    op.create_index('ix_doctor_links_doctor_id', 'doctor_links', ['doctor_id'])


def downgrade() -> None:
    op.drop_index('ix_doctor_links_doctor_id', table_name='doctor_links')
    op.drop_index('ix_doctor_links_patient_id', table_name='doctor_links')
    op.drop_table('doctor_links')
    with op.batch_alter_table('users') as b:
        b.drop_column('notif_permission')
        b.drop_column('last_seen_at')
    op.execute("DELETE FROM caregiver_links WHERE caregiver_id IS NULL OR status <> 'accepted'")
    with op.batch_alter_table('caregiver_links') as b:
        b.drop_constraint('uq_caregiver_links_invite_code', type_='unique')
        for c in ('responded_at', 'created_at', 'invite_expires_at', 'invite_code', 'share_history',
                  'share_medical_context', 'share_location', 'priority', 'relationship', 'status'):
            b.drop_column(c)
        b.alter_column('caregiver_id', existing_type=sa.Integer(), nullable=False)
