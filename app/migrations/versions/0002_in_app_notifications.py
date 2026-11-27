"""phase 1: SMS replaced by an in-app notification inbox

Revision ID: 0002_in_app_notifications
Revises: 0001_baseline
Create Date: 2026-11-27
"""
from alembic import op
import sqlalchemy as sa

revision = '0002_in_app_notifications'
down_revision = '0001_baseline'
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    with op.batch_alter_table('notifications') as b:
        b.add_column(sa.Column('user_id', sa.Integer(), nullable=True))
        b.add_column(sa.Column('alert_id', sa.Integer(), nullable=True))
        b.add_column(sa.Column('kind', sa.String(length=40), nullable=True))
        b.add_column(sa.Column('title', sa.String(length=200), nullable=True))
        b.add_column(sa.Column('body', sa.Text(), nullable=True))
        b.add_column(sa.Column('data', sa.Text(), nullable=True))
        b.add_column(sa.Column('priority', sa.String(length=20), nullable=True))
        b.add_column(sa.Column('channel', sa.String(length=20), nullable=True))
        b.add_column(sa.Column('created_at', TS, nullable=True))
        b.add_column(sa.Column('delivered_at', TS, nullable=True))
        b.add_column(sa.Column('seen_at', TS, nullable=True))
        b.add_column(sa.Column('acknowledged_at', TS, nullable=True))
        b.alter_column('action_id', existing_type=sa.Integer(), nullable=True)
    # keep the history of old SMS notifications: they become "caregiver_alert" rows
    op.execute("""
        UPDATE notifications SET
          user_id = caregiver_id, created_at = sent_at, kind = 'caregiver_alert', title = 'Maganty alert',
          body = '', priority = 'normal', channel = 'sms',
          delivered_at = CASE WHEN status = 'delivered' THEN sent_at ELSE NULL END,
          alert_id = (SELECT actions.alert_id FROM actions WHERE actions.action_id = notifications.action_id)
    """)
    with op.batch_alter_table('notifications') as b:
        b.drop_index('ix_notifications_provider_sid')
        b.drop_column('provider_sid')
        b.drop_column('status')
        b.drop_column('sent_at')
        b.drop_column('caregiver_id')
        for col, typ in (('user_id', sa.Integer()), ('kind', sa.String(40)), ('title', sa.String(200)), ('body', sa.Text()),
                         ('priority', sa.String(20)), ('channel', sa.String(20)), ('created_at', TS)):
            b.alter_column(col, existing_type=typ, nullable=False)
        b.create_foreign_key('fk_notifications_user_id_users', 'users', ['user_id'], ['user_id'])
        b.create_foreign_key('fk_notifications_alert_id_alerts', 'alerts', ['alert_id'], ['alert_id'])
        b.create_index('ix_notifications_user_id', ['user_id'])
        b.create_index('ix_notifications_alert_id', ['alert_id'])


def downgrade() -> None:
    with op.batch_alter_table('notifications') as b:
        b.add_column(sa.Column('caregiver_id', sa.Integer(), nullable=True))
        b.add_column(sa.Column('provider_sid', sa.String(length=64), nullable=True))
        b.add_column(sa.Column('status', sa.String(length=20), nullable=True))
        b.add_column(sa.Column('sent_at', TS, nullable=True))
    op.execute("DELETE FROM notifications WHERE action_id IS NULL")
    op.execute("""UPDATE notifications SET caregiver_id = user_id, sent_at = created_at,
                  status = CASE WHEN delivered_at IS NULL THEN 'sent' ELSE 'delivered' END""")
    with op.batch_alter_table('notifications') as b:
        b.drop_index('ix_notifications_alert_id')
        b.drop_index('ix_notifications_user_id')
        b.drop_constraint('fk_notifications_alert_id_alerts', type_='foreignkey')
        b.drop_constraint('fk_notifications_user_id_users', type_='foreignkey')
        for col in ('user_id', 'alert_id', 'kind', 'title', 'body', 'data', 'priority', 'channel', 'created_at',
                    'delivered_at', 'seen_at', 'acknowledged_at'):
            b.drop_column(col)
        b.alter_column('caregiver_id', existing_type=sa.Integer(), nullable=False)
        b.alter_column('action_id', existing_type=sa.Integer(), nullable=False)
        b.create_foreign_key('fk_notifications_caregiver_id_users', 'users', ['caregiver_id'], ['user_id'])
        b.create_index('ix_notifications_provider_sid', ['provider_sid'])
