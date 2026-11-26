PHASE 1 — DATA FOUNDATION, INGESTION ENGINE & PEOPLE SEARCH

Estimated duration: Weeks 1–3

Primary objective: Build a complete, reliable data and search foundation that works independently of AI.

Phase completion milestone: Users can search companies and employees, open professional profiles, filter results, and inspect the sources supporting each record.

1.1 Project architecture and environment

Create a monorepo containing:

apps/web: Next.js frontend.

apps/api: FastAPI backend.

workers: Data discovery and processing jobs.

packages/contracts: Generated OpenAPI client types.

evaluation: Search and extraction benchmark fixtures.

scripts: Database seeding and ingestion utilities.

docs: Architecture decisions, source policies and API specifications.

Technology stack

Frontend:

Next.js with TypeScript

Tailwind CSS

shadcn/ui

TanStack Query

React Hook Form and Zod where useful

Backend:

Python

FastAPI

SQLAlchemy 2.0

Alembic

Pydantic

Database and retrieval:

PostgreSQL

pgvector extension

pg_trgm extension

PostgreSQL full-text search

Data processing:

httpx

BeautifulSoup

trafilatura

Playwright for permitted dynamic pages

RapidFuzz

PostgreSQL-backed background jobs

Infrastructure:

Docker Compose

GitHub Actions within free allowances

Local file storage

Structured application logging

Implementation tasks

Initialize the monorepo.

Create frontend and backend applications.

Configure Docker Compose.

Start PostgreSQL with the required extensions.

Configure environment variables and secrets.

Create database connection management.

Configure Alembic migrations.

Implement basic authentication and user roles.

Configure linting, formatting, type checking and tests.

Add an OpenAPI specification and generated frontend API types.

Acceptance criteria: The frontend, backend and database start locally through documented commands, and CI checks pass.

1.2 Free data-source validation — mandatory gate

Before implementing a large ingestion system, validate whether permitted free sources can actually produce useful employee records.

Approved source categories to investigate

Official company team pages.

Public leadership biographies.

Company engineering blog authors.

Public company press releases.

Conference speaker biographies.

Public professional directories whose terms permit the intended processing.

User-authorized CSV or JSON datasets.

Common Crawl for optional historical URL discovery.

Common Crawl must not be treated as a live employee database.

Avoid unauthorized LinkedIn scraping, account automation, CAPTCHA bypassing, proxy rotation and restricted data collection.

Proof of concept

Select 5–10 companies and attempt to obtain 50–100 real, source-backed professional records.

For every candidate source, document:

Website and URL.

Access method.

Terms and permitted uses.

Restrictions on storage, publication and redistribution.

Refresh limitations.

Types of available professional information.

Use a source allowlist enforced by the backend.

Validation criteria

Every accepted record has a permitted source.

Every displayed factual field has supporting evidence.

Extracted names, companies and titles are manually checked on a sample.

Ambiguous identities are not automatically merged.

All retained information complies with the approved use of the source.

The dataset is useful enough to support a convincing search demonstration.

Go/no-go decision: If free public sources cannot support a useful dataset, proceed using authorized user imports and curated company directories. Do not solve inadequate coverage by scraping restricted platforms.

1.3 Design the professional data model

Implement these core database tables:

Identity and organizational data

users

id

email

password_hash or external_auth_id

role

created_at

companies

id

name

normalized_name

domain

industry

headquarters

employee_count_range

parent_company_id

created_at

updated_at

company_aliases

id

company_id

alias

people

id

full_name

normalized_name

headline

location

professional_summary

verification_status

last_verified_at

created_at

updated_at

person_identifiers

id

person_id

identifier_type

identifier_value

source_id

Employment and professional history

employment_history

id

person_id

company_id

title

normalized_title

department

seniority

location

start_date

end_date

employment_status

skills

id

name

normalized_name

person_skills

person_id

skill_id

education

id

person_id

institution

degree

start_year

end_year

Employment status must explicitly distinguish current, former and unknown. A missing employment end date does not prove that somebody currently works at the company.

Source evidence and provenance

source_registry

id

source_domain

source_type

permission_status

usage_policy

last_reviewed_at

source_documents

id

source_registry_id

source_url

retrieved_at

content_hash

evidence_location

retention_status

field_observations

id

entity_type

entity_id

field_name

observed_value

source_document_id

confidence_score

observed_at

Background processing

ingestion_jobs

id

company_id

source_id

status

attempt_count

started_at

completed_at

error_message

entity_merge_reviews

id

candidate_person_id

existing_person_id

match_score

review_status

Search and application data

profile_embeddings

id

person_id

embedding

embedding_model

content_hash

updated_at

saved_searches

id

user_id

name

filters_json

created_at

search_sessions

id

user_id

active_filters_json

created_at

updated_at

Governance

suppression_records

id

subject_key

reason

created_at

privacy_requests

id

request_type

subject_reference

status

created_at

Add foreign keys, uniqueness constraints, database indexes and appropriate cascade behavior.

Do not store unnecessary sensitive personal details or unsupported inferred attributes.

1.4 Build the data ingestion pipeline

Implement the following pipeline:

Company resolution → Source discovery → HTTP retrieval → Extraction → Normalization → Validation → Entity resolution → Persistence → Search indexing

Step 1 — Resolve the company

Input: Company name or domain.

Output:

Canonical company identifier.

Verified domain.

Known aliases.

Permitted source locations.

Step 2 — Discover candidate pages

For each company, identify relevant pages from approved sources.

Support manually seeded URLs first.

Maintain provenance and a discovery history.

Step 3 — Retrieve and parse content

Use httpx, BeautifulSoup and trafilatura.

Use Playwright only when a source permits the required automated interaction.

Implement:

URL validation.

SSRF protection.

Timeouts.

Domain restrictions.

robots and source-policy checks.

Rate limits.

Content size limits.

Retry handling.

Step 4 — Extract professional information

Start with structured HTML extraction.

Extract only evidence-supported fields:

Name.

Role.

Company.

Location.

Professional description.

Public work history.

Skills explicitly mentioned.

Create a common Pydantic extraction schema.

Step 5 — Normalize extracted fields

Standardize:

Company identity.

Job titles.

Locations.

Seniority.

Skills.

Employment dates.

Preserve the original source values in field observations.

Step 6 — Resolve duplicate entities

Use:

Stable external identifiers where permitted.

Normalized person names.

Company associations.

Location.

Employment history.

RapidFuzz similarity.

Never merge two people solely because they share the same name and employer.

Automatically merge only when evidence meets a defined high-confidence rule. Queue ambiguous cases for manual review.

Step 7 — Persist data

Store employee records, their employment history, field-level evidence and source metadata.

Use transactions, content hashing and idempotent upserts.

Support deletion and suppression from the start.

Step 8 — Background execution

Implement a PostgreSQL-backed job queue with:

Pending, running, retrying, failed and completed states.

Worker locking.

Bounded retries.

Execution timeouts.

Idempotency.

Cancellation.

Job logs.

Source-specific rate limiting.

Hide queue implementation behind an internal interface so the system can migrate to Celery or another job runner later.

1.5 Build the traditional search engine

Develop a search service that queries professional records through PostgreSQL.

Supported filters

Current company.

Previous company.

Job title.

Department.

Seniority.

Location.

Skills.

Industry.

Company size.

Experience when reliable dates are available.

Search functionality

Implement:

Normalized exact filtering.

Keyword search using PostgreSQL FTS.

Fuzzy matching using pg_trgm.

Stable sorting.

Cursor-based pagination.

Indexed counts.

Source-based freshness indicators.

Empty-result explanations.

Company and identity matching should use canonical database identifiers instead of fragile raw string comparisons.

Core API endpoints

GET /api/v1/companies

GET /api/v1/companies/{id}

GET /api/v1/companies/{id}/people

POST /api/v1/people/search

GET /api/v1/people/{id}

GET /api/v1/people/{id}/employment

GET /api/v1/people/{id}/sources

Document authentication, pagination, response schemas, error behavior and access limits.

1.6 Build the Phase 1 frontend

Create the following initial pages:

Login and account page.

Main dashboard.

Company directory.

Company details.

Employee search.

Employee profile.

Search interface

Provide:

Search bar.

Company selector.

Role and location filters.

Seniority and skills filters.

Paginated result cards or tables.

Profile details.

Source links.

Last-observed information.

Coverage limitations.

Display "No matching indexed employees found" instead of implying that no employees exist.

1.7 Phase 1 testing

Write tests for:

Database relationships and migrations.

Company alias resolution.

Ingestion source restrictions.

Extraction validation.

Duplicate detection.

Idempotent writes.

Source provenance.

Search filters.

Pagination.

Authentication.

Data removal and suppression.

PHASE 1 COMPLETION GATE

Phase 1 is complete when:

The application runs locally.

At least 100 usable source-backed records are available, or an explicitly accepted authorized-import dataset is in place.

Users can find companies and search indexed employees.

Every displayed factual field has traceable evidence.

People profiles and employment history work correctly.

The database remains consistent across repeated ingestion.

Fundamental security and privacy controls are operational.

Core tests pass.

Result: A fully functional professional employee directory, without AI.