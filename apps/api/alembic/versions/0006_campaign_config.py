"""Add campaign configuration fields.

Revision ID: 0006_campaign_config
Revises: 0005_campaigns
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_campaign_config"
down_revision = "0005_campaigns"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("campaigns", sa.Column("objective", sa.String(64), nullable=True))
    op.add_column("campaigns", sa.Column("target_audience", sa.Text(), nullable=True))
    op.add_column("campaigns", sa.Column("system_prompt", sa.Text(), nullable=True))
    op.add_column("campaigns", sa.Column("tone_style", sa.String(64), nullable=True))
    op.add_column("campaigns", sa.Column("personalization_instructions", sa.Text(), nullable=True))
    op.add_column("campaigns", sa.Column("email_length", sa.String(32), nullable=True))
    op.add_column("campaigns", sa.Column("call_to_action", sa.Text(), nullable=True))
    op.add_column("campaigns", sa.Column("email_sending_mode", sa.String(32), nullable=True))


def downgrade():
    op.drop_column("campaigns", "email_sending_mode")
    op.drop_column("campaigns", "call_to_action")
    op.drop_column("campaigns", "email_length")
    op.drop_column("campaigns", "personalization_instructions")
    op.drop_column("campaigns", "tone_style")
    op.drop_column("campaigns", "system_prompt")
    op.drop_column("campaigns", "target_audience")
    op.drop_column("campaigns", "objective")
