"""Add Day 2 campaign_contacts and contact_runs tables.

Revision ID: 0011_leadgen_contacts
Revises: 0010_leadgen_discovery
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0011_leadgen_contacts"
down_revision = "0010_leadgen_discovery"
branch_labels = None
depends_on = None

JsonType = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade():
    op.create_table(
        "campaign_contacts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "person_id",
            sa.Integer(),
            sa.ForeignKey("people.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("name_key", sa.String(255), nullable=False, server_default=""),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("normalized_title", sa.Text(), nullable=True),
        sa.Column("role_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("contact_type", sa.String(16), nullable=False, server_default="person"),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("email_type", sa.String(16), nullable=True),
        sa.Column("email_mx_ok", sa.Boolean(), nullable=True),
        sa.Column("phone", sa.String(64), nullable=True),
        sa.Column("phone_type", sa.String(16), nullable=True),
        sa.Column("source_kind", sa.String(32), nullable=False),
        sa.Column("source_url", sa.String(1024), nullable=False),
        sa.Column("evidence_snippet", sa.Text(), nullable=False, server_default=""),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(16), nullable=False, server_default="candidate"),
        sa.Column("meta", JsonType, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint(
            "campaign_id",
            "company_id",
            "name_key",
            "source_url",
            name="uq_campaign_contacts_idem",
        ),
    )
    op.create_index("ix_campaign_contacts_campaign_id", "campaign_contacts", ["campaign_id"])
    op.create_index("ix_campaign_contacts_company_id", "campaign_contacts", ["company_id"])
    op.create_index("ix_campaign_contacts_person_id", "campaign_contacts", ["person_id"])
    op.create_index("ix_campaign_contacts_status", "campaign_contacts", ["status"])

    op.create_table(
        "contact_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stage", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("found_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("api_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_contact_runs_campaign_id", "contact_runs", ["campaign_id"])
    op.create_index("ix_contact_runs_company_id", "contact_runs", ["company_id"])


def downgrade():
    op.drop_index("ix_contact_runs_company_id", table_name="contact_runs")
    op.drop_index("ix_contact_runs_campaign_id", table_name="contact_runs")
    op.drop_table("contact_runs")
    op.drop_index("ix_campaign_contacts_status", table_name="campaign_contacts")
    op.drop_index("ix_campaign_contacts_person_id", table_name="campaign_contacts")
    op.drop_index("ix_campaign_contacts_company_id", table_name="campaign_contacts")
    op.drop_index("ix_campaign_contacts_campaign_id", table_name="campaign_contacts")
    op.drop_table("campaign_contacts")
