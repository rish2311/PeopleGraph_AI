"""Add campaign outreach config fields and execution tracking for n8n.

Revision ID: 0008_campaign_executions_n8n
Revises: 0007_campaign_member_emails
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008_campaign_executions_n8n"
down_revision = "0007_campaign_member_emails"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("campaigns", sa.Column("product_service_context", sa.Text(), nullable=True))
    op.add_column("campaigns", sa.Column("value_proposition", sa.Text(), nullable=True))
    op.add_column("campaigns", sa.Column("research_instructions", sa.Text(), nullable=True))
    op.add_column("campaigns", sa.Column("restrictions", sa.Text(), nullable=True))
    op.add_column(
        "campaigns",
        sa.Column("research_config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "campaigns",
        sa.Column("config_version", sa.Integer(), nullable=False, server_default="1"),
    )

    op.add_column("campaign_members", sa.Column("latest_execution_id", sa.String(36), nullable=True))
    op.create_index("ix_campaign_members_latest_execution_id", "campaign_members", ["latest_execution_id"])

    op.create_table(
        "campaign_executions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("campaign_id", sa.Integer(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "member_id",
            sa.Integer(),
            sa.ForeignKey("campaign_members.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("person_id", sa.Integer(), sa.ForeignKey("people.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("config_version", sa.Integer(), nullable=False),
        sa.Column("config_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("request_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("n8n_execution_ref", sa.String(255), nullable=True),
        sa.Column("email_subject", sa.String(500), nullable=True),
        sa.Column("email_body", sa.Text(), nullable=True),
        sa.Column("personalization_rationale", sa.Text(), nullable=True),
        sa.Column("research_summary", sa.Text(), nullable=True),
        sa.Column("research_sources", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retryable", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("dispatch_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("idempotency_key", name="uq_campaign_executions_idempotency_key"),
    )
    op.create_index("ix_campaign_executions_campaign_id", "campaign_executions", ["campaign_id"])
    op.create_index("ix_campaign_executions_member_id", "campaign_executions", ["member_id"])
    op.create_index("ix_campaign_executions_person_id", "campaign_executions", ["person_id"])
    op.create_index("ix_campaign_executions_user_id", "campaign_executions", ["user_id"])
    op.create_index("ix_campaign_executions_status", "campaign_executions", ["status"])


def downgrade():
    op.drop_index("ix_campaign_executions_status", table_name="campaign_executions")
    op.drop_index("ix_campaign_executions_user_id", table_name="campaign_executions")
    op.drop_index("ix_campaign_executions_person_id", table_name="campaign_executions")
    op.drop_index("ix_campaign_executions_member_id", table_name="campaign_executions")
    op.drop_index("ix_campaign_executions_campaign_id", table_name="campaign_executions")
    op.drop_table("campaign_executions")

    op.drop_index("ix_campaign_members_latest_execution_id", table_name="campaign_members")
    op.drop_column("campaign_members", "latest_execution_id")

    op.drop_column("campaigns", "config_version")
    op.drop_column("campaigns", "research_config")
    op.drop_column("campaigns", "restrictions")
    op.drop_column("campaigns", "research_instructions")
    op.drop_column("campaigns", "value_proposition")
    op.drop_column("campaigns", "product_service_context")
