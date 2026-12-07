"""Add leads ownership table linking users to people.

Revision ID: 0004_leads
Revises: 0003_users
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_leads"
down_revision = "0003_users"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "leads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("person_id", sa.Integer(), sa.ForeignKey("people.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "person_id", name="uq_leads_user_person"),
    )
    op.create_index("ix_leads_user_id", "leads", ["user_id"])
    op.create_index("ix_leads_person_id", "leads", ["person_id"])


def downgrade():
    op.drop_index("ix_leads_person_id", table_name="leads")
    op.drop_index("ix_leads_user_id", table_name="leads")
    op.drop_table("leads")
