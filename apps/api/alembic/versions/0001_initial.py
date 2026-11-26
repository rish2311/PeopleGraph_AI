"""Initial companies and people search foundation.

Revision ID: 0001_initial
Revises:
"""
from alembic import op
import sqlalchemy as sa
revision = '0001_initial'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')
    op.execute('CREATE EXTENSION IF NOT EXISTS pg_trgm')
    op.create_table('companies',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('normalized_name', sa.String(255), nullable=False),
        sa.Column('domain', sa.String(255), nullable=False, unique=True),
        sa.Column('industry', sa.String(255)))
    op.create_index('ix_companies_normalized_name', 'companies', ['normalized_name'])
    op.create_table('people',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('full_name', sa.String(255), nullable=False),
        sa.Column('normalized_name', sa.String(255), nullable=False),
        sa.Column('headline', sa.String(255)),
        sa.Column('location', sa.String(255)),
        sa.Column('summary', sa.Text()))
    op.create_index('ix_people_normalized_name', 'people', ['normalized_name'])
    op.create_table('employment_history',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('person_id', sa.Integer(), sa.ForeignKey('people.id', ondelete='CASCADE'), nullable=False),
        sa.Column('company_id', sa.Integer(), sa.ForeignKey('companies.id'), nullable=False),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='unknown'))
    op.create_index('ix_employment_person_id', 'employment_history', ['person_id'])
    op.create_index('ix_employment_company_id', 'employment_history', ['company_id'])
    op.create_table('source_observations',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('person_id', sa.Integer(), sa.ForeignKey('people.id', ondelete='CASCADE'), nullable=False),
        sa.Column('source_type', sa.String(50), nullable=False),
        sa.Column('source_reference', sa.String(1024), nullable=False),
        sa.Column('observed_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))

def downgrade():
    op.drop_table('source_observations')
    op.drop_index('ix_employment_company_id', table_name='employment_history')
    op.drop_index('ix_employment_person_id', table_name='employment_history')
    op.drop_table('employment_history')
    op.drop_index('ix_people_normalized_name', table_name='people')
    op.drop_table('people')
    op.drop_index('ix_companies_normalized_name', table_name='companies')
    op.drop_table('companies')
