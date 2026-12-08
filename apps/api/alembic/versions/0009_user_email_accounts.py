"""Add connected OAuth email accounts and campaign send fields.

Revision ID: 0009_user_email_accounts
Revises: 0008_campaign_executions_n8n
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_user_email_accounts"
down_revision = "0008_campaign_executions_n8n"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("campaign_members", sa.Column("email_sent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("campaign_members", sa.Column("email_send_error", sa.Text(), nullable=True))

    op.create_table(
        "user_email_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("email_address", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(255), nullable=True),
        sa.Column("access_token_enc", sa.Text(), nullable=False),
        sa.Column("refresh_token_enc", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scopes", sa.Text(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint(
            "user_id",
            "provider",
            "email_address",
            name="uq_user_email_accounts_user_provider_email",
        ),
    )
    op.create_index("ix_user_email_accounts_user_id", "user_email_accounts", ["user_id"])


def downgrade():
    op.drop_index("ix_user_email_accounts_user_id", table_name="user_email_accounts")
    op.drop_table("user_email_accounts")
    op.drop_column("campaign_members", "email_send_error")
    op.drop_column("campaign_members", "email_sent_at")
