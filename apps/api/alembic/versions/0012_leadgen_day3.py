"""Add Day 3 prompt column, contact review_status, and lead query indexes.

Revision ID: 0012_leadgen_day3
Revises: 0011_leadgen_contacts
"""
from alembic import op
import sqlalchemy as sa

revision = "0012_leadgen_day3"
down_revision = "0011_leadgen_contacts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("leadgen_campaigns", sa.Column("prompt", sa.Text(), nullable=True))
    op.add_column(
        "campaign_contacts",
        sa.Column("review_status", sa.String(16), nullable=False, server_default="new"),
    )
    op.create_index("ix_campaign_contacts_review_status", "campaign_contacts", ["review_status"])
    op.create_index(
        "ix_campaign_contacts_camp_review",
        "campaign_contacts",
        ["campaign_id", "review_status"],
    )
    op.create_index(
        "ix_campaign_contacts_camp_conf",
        "campaign_contacts",
        ["campaign_id", "confidence"],
    )


def downgrade():
    op.drop_index("ix_campaign_contacts_camp_conf", table_name="campaign_contacts")
    op.drop_index("ix_campaign_contacts_camp_review", table_name="campaign_contacts")
    op.drop_index("ix_campaign_contacts_review_status", table_name="campaign_contacts")
    op.drop_column("campaign_contacts", "review_status")
    op.drop_column("leadgen_campaigns", "prompt")
