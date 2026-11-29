"""Add fictional demo email and phone on people.

Revision ID: 0002_contact
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_contact"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("people", sa.Column("email", sa.String(255), nullable=True))
    op.add_column("people", sa.Column("phone", sa.String(50), nullable=True))


def downgrade():
    op.drop_column("people", "phone")
    op.drop_column("people", "email")
