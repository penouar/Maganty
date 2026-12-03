"""phase B: accounts (doctor role, refresh tokens, lockout, password reset, onboarding, account deletion)

Revision ID: 0005_accounts
Revises: 0004_voice
Create Date: 2026-12-03
"""
from alembic import op
import sqlalchemy as sa


revision = '0005_accounts'
down_revision = '0004_voice'
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # PostgreSQL 12+: allowed inside the migration transaction as long as 'doctor' is not USED in it (it isn't)
        op.execute("ALTER TYPE role ADD VALUE IF NOT EXISTS 'doctor'")
    with op.batch_alter_table('users') as b:
        b.add_column(sa.Column('language', sa.String(length=10), server_default='darija', nullable=False))
        b.add_column(sa.Column('token_version', sa.Integer(), server_default='0', nullable=False))
        b.add_column(sa.Column('failed_logins', sa.Integer(), server_default='0', nullable=False))
        b.add_column(sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column('terms_accepted_at', sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column('onboarded_at', sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('patient_settings', sa.Column('consent_answered_at', sa.DateTime(timezone=True), nullable=True))
    # accounts that existed before onboarding: they already set themselves up, do not force the wizard on them
    op.execute("UPDATE users SET onboarded_at = created_at WHERE role = 'patient'")
    op.execute("UPDATE patient_settings SET consent_answered_at = consent_date WHERE consent_date IS NOT NULL")
    op.execute("UPDATE users SET language = (SELECT language FROM patient_settings "
               "WHERE patient_settings.patient_id = users.user_id) "
               "WHERE EXISTS (SELECT 1 FROM patient_settings WHERE patient_settings.patient_id = users.user_id)")
    op.create_table('refresh_tokens',
        sa.Column('token_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('family', sa.String(length=32), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('rotated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.user_id']),
        sa.PrimaryKeyConstraint('token_id'),
        sa.UniqueConstraint('token_hash'),
    )
    op.create_index('ix_refresh_tokens_user_id', 'refresh_tokens', ['user_id'])
    op.create_index('ix_refresh_tokens_family', 'refresh_tokens', ['family'])
    op.create_table('password_resets',
        sa.Column('reset_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.user_id']),
        sa.PrimaryKeyConstraint('reset_id'),
        sa.UniqueConstraint('token_hash'),
    )
    op.create_index('ix_password_resets_user_id', 'password_resets', ['user_id'])


def downgrade() -> None:
    op.drop_index('ix_password_resets_user_id', table_name='password_resets')
    op.drop_table('password_resets')
    op.drop_index('ix_refresh_tokens_family', table_name='refresh_tokens')
    op.drop_index('ix_refresh_tokens_user_id', table_name='refresh_tokens')
    op.drop_table('refresh_tokens')
    op.drop_column('patient_settings', 'consent_answered_at')
    with op.batch_alter_table('users') as b:
        for c in ('deleted_at', 'onboarded_at', 'terms_accepted_at', 'locked_until', 'failed_logins', 'token_version',
                  'language'):
            b.drop_column(c)
    # PostgreSQL cannot drop an enum value; 'doctor' stays in the type (harmless).
