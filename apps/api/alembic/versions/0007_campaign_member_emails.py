"""Add generated email fields on campaign members.

Revision ID: 0007_campaign_member_emails
Revises: 0006_campaign_config
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_campaign_member_emails"
down_revision = "0006_campaign_config"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("campaign_members", sa.Column("email_subject", sa.String(500), nullable=True))
    op.add_column("campaign_members", sa.Column("email_body", sa.Text(), nullable=True))
    op.add_column(
        "campaign_members",
        sa.Column("email_status", sa.String(32), nullable=False, server_default="pending"),
    )
    op.add_column(
        "campaign_members",
        sa.Column("email_generated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    op.drop_column("campaign_members", "email_generated_at")
    op.drop_column("campaign_members", "email_status")
    op.drop_column("campaign_members", "email_body")
    op.drop_column("campaign_members", "email_subject")
