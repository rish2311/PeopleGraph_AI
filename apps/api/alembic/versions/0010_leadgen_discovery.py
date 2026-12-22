"""Add leadgen company discovery tables and extend companies.

Revision ID: 0010_leadgen_discovery
Revises: 0009_user_email_accounts
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0010_leadgen_discovery"
down_revision = "0009_user_email_accounts"
branch_labels = None
depends_on = None

JsonType = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade():
    # Extend global companies table (keep domain unique, allow NULL for domainless firms).
    op.alter_column("companies", "domain", existing_type=sa.String(255), nullable=True)
    op.add_column("companies", sa.Column("phone", sa.String(50), nullable=True))
    op.add_column("companies", sa.Column("address", sa.Text(), nullable=True))
    op.add_column("companies", sa.Column("city", sa.String(120), nullable=True))
    op.add_column("companies", sa.Column("pincode", sa.String(20), nullable=True))
    op.add_column("companies", sa.Column("lat", sa.Float(), nullable=True))
    op.add_column("companies", sa.Column("lng", sa.Float(), nullable=True))
    op.add_column("companies", sa.Column("website", sa.String(1024), nullable=True))
    op.add_column("companies", sa.Column("places_id", sa.String(255), nullable=True))
    op.add_column("companies", sa.Column("places_types", JsonType, nullable=True))
    op.add_column(
        "companies",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    )
    op.create_index("ix_companies_phone", "companies", ["phone"])
    op.create_index("ix_companies_places_id", "companies", ["places_id"])

    op.create_table(
        "leadgen_campaigns",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("industry", sa.String(255), nullable=False),
        sa.Column("location", sa.String(255), nullable=False),
        sa.Column("role", sa.String(255), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("config", JsonType, nullable=True),
        sa.Column("summary", JsonType, nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_leadgen_campaigns_status", "leadgen_campaigns", ["status"])

    op.create_table(
        "search_seeds",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("query", sa.String(500), nullable=False),
        sa.Column("sub_segment", sa.String(255), nullable=True),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
        sa.Column("radius_m", sa.Integer(), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("result_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("new_company_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_search_seeds_campaign_id", "search_seeds", ["campaign_id"])
    op.create_index("ix_search_seeds_status", "search_seeds", ["status"])

    op.create_table(
        "raw_hits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "seed_id",
            sa.Integer(),
            sa.ForeignKey("search_seeds.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("name", sa.String(500), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("phone", sa.String(64), nullable=True),
        sa.Column("website", sa.String(1024), nullable=True),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
        sa.Column("external_id", sa.String(255), nullable=True),
        sa.Column("payload", JsonType, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_raw_hits_campaign_id", "raw_hits", ["campaign_id"])
    op.create_index("ix_raw_hits_seed_id", "raw_hits", ["seed_id"])
    op.create_index("ix_raw_hits_source", "raw_hits", ["source"])

    op.create_table(
        "leadgen_campaign_companies",
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("is_company", sa.Boolean(), nullable=True),
        sa.Column("matches_industry", sa.Boolean(), nullable=True),
        sa.Column("location_ok", sa.Boolean(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("sub_segment", sa.String(255), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_leadgen_campaign_companies_status", "leadgen_campaign_companies", ["status"])

    op.create_table(
        "company_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("url", sa.String(2048), nullable=True),
        sa.Column(
            "seed_id",
            sa.Integer(),
            sa.ForeignKey("search_seeds.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_company_sources_company_id", "company_sources", ["company_id"])
    op.create_index("ix_company_sources_campaign_id", "company_sources", ["campaign_id"])

    op.create_table(
        "fetch_cache",
        sa.Column("url", sa.String(2048), primary_key=True),
        sa.Column("final_url", sa.String(2048), nullable=True),
        sa.Column("status", sa.Integer(), nullable=True),
        sa.Column("content_type", sa.String(255), nullable=True),
        sa.Column("text_content", sa.Text(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("error", sa.String(255), nullable=True),
    )
    op.create_index("ix_fetch_cache_fetched_at", "fetch_cache", ["fetched_at"])

    op.create_table(
        "llm_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("step", sa.String(64), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_llm_usage_campaign_id", "llm_usage", ["campaign_id"])

    op.create_table(
        "leadgen_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("job_type", sa.String(64), nullable=False),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("leadgen_campaigns.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("payload", JsonType, nullable=False, server_default="{}"),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("dedupe_key", sa.String(255), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("run_after", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("locked_by", sa.String(128), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("dedupe_key", name="uq_leadgen_jobs_dedupe_key"),
    )
    op.create_index("ix_leadgen_jobs_job_type", "leadgen_jobs", ["job_type"])
    op.create_index("ix_leadgen_jobs_campaign_id", "leadgen_jobs", ["campaign_id"])
    op.create_index("ix_leadgen_jobs_status", "leadgen_jobs", ["status"])
    op.create_index("ix_leadgen_jobs_status_run_after", "leadgen_jobs", ["status", "run_after"])

    op.create_table(
        "rate_limits",
        sa.Column("key", sa.String(255), primary_key=True),
        sa.Column("next_allowed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "suppression_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("value", sa.String(255), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("kind", "value", name="uq_suppression_kind_value"),
    )
    op.create_index("ix_suppression_entries_value", "suppression_entries", ["value"])


def downgrade():
    op.drop_index("ix_suppression_entries_value", table_name="suppression_entries")
    op.drop_table("suppression_entries")
    op.drop_table("rate_limits")
    op.drop_index("ix_leadgen_jobs_status_run_after", table_name="leadgen_jobs")
    op.drop_index("ix_leadgen_jobs_status", table_name="leadgen_jobs")
    op.drop_index("ix_leadgen_jobs_campaign_id", table_name="leadgen_jobs")
    op.drop_index("ix_leadgen_jobs_job_type", table_name="leadgen_jobs")
    op.drop_table("leadgen_jobs")
    op.drop_index("ix_llm_usage_campaign_id", table_name="llm_usage")
    op.drop_table("llm_usage")
    op.drop_index("ix_fetch_cache_fetched_at", table_name="fetch_cache")
    op.drop_table("fetch_cache")
    op.drop_index("ix_company_sources_campaign_id", table_name="company_sources")
    op.drop_index("ix_company_sources_company_id", table_name="company_sources")
    op.drop_table("company_sources")
    op.drop_index("ix_leadgen_campaign_companies_status", table_name="leadgen_campaign_companies")
    op.drop_table("leadgen_campaign_companies")
    op.drop_index("ix_raw_hits_source", table_name="raw_hits")
    op.drop_index("ix_raw_hits_seed_id", table_name="raw_hits")
    op.drop_index("ix_raw_hits_campaign_id", table_name="raw_hits")
    op.drop_table("raw_hits")
    op.drop_index("ix_search_seeds_status", table_name="search_seeds")
    op.drop_index("ix_search_seeds_campaign_id", table_name="search_seeds")
    op.drop_table("search_seeds")
    op.drop_index("ix_leadgen_campaigns_status", table_name="leadgen_campaigns")
    op.drop_table("leadgen_campaigns")
    op.drop_index("ix_companies_places_id", table_name="companies")
    op.drop_index("ix_companies_phone", table_name="companies")
    op.drop_column("companies", "updated_at")
    op.drop_column("companies", "places_types")
    op.drop_column("companies", "places_id")
    op.drop_column("companies", "website")
    op.drop_column("companies", "lng")
    op.drop_column("companies", "lat")
    op.drop_column("companies", "pincode")
    op.drop_column("companies", "city")
    op.drop_column("companies", "address")
    op.drop_column("companies", "phone")
    op.alter_column("companies", "domain", existing_type=sa.String(255), nullable=False)
