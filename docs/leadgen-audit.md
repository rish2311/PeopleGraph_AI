# Lead Generation Audit (`docs/leadgen-audit.md`)

Audit conducted before implementing `day1.md` (Company Discovery). Where `day1.md` assumed modules from a different template/branch, the actual repository state below wins.

## Summary of deviations from `day1.md`
1. **No `modules/ingestion`, `modules/discovery`, `modules/governance`, `modules/ai`, `modules/search`, `core/sanitize.py`, or `scripts/generate_contracts.py` exist in this repo.** They must be built fresh (minimal, focused versions) inside `apps/api/app/core/` and `apps/api/app/modules/leadgen/`.
2. **`workers/` only contains `README.md` and `__init__.py`.** There is no Postgres-backed job queue or `workers/runner.py` yet. We will add a clean Postgres-backed queue module (`apps/api/app/modules/leadgen/queue.py`) with `FOR UPDATE SKIP LOCKED`, leases/heartbeats, retries, `dedupe_key`, fair claiming, and a CLI worker runner (`apps/api/app/modules/leadgen/worker.py` / `scripts/leadgen_worker.py`).
3. **Alembic head is `0009_user_email_accounts`, not `0004_*`.** The new migration will be `0010_leadgen_discovery.py` with `down_revision = "0009_user_email_accounts"`.
4. **An outreach `campaigns` table and `modules/campaigns` already exist** (user-owned email outreach campaigns tied to `people` via `campaign_members`). Rather than overloading `campaigns` with incompatible NOT NULL / outreach-only fields, we create dedicated `leadgen_campaigns` (or keep `campaigns` untouched for outreach) while keeping the global `companies` table shared and extended cleanly.
5. **Existing tests run on SQLite in-memory** using `JsonType = JSON().with_variant(JSONB(), "postgresql")`. All new SQLAlchemy models must follow this convention so unit tests pass without Postgres while Alembic migrations use Postgres `JSONB`.

---

## Detailed Findings

### 1. Existing Campaign / Lead code
- `apps/api/app/db/models.py`:
  - `Lead` (`leads` table): links `user_id` + `person_id` (unique pair). Represents saved directory people, not discovered companies.
  - `Campaign` (`campaigns` table): user-owned **email outreach** campaign (`name`, `objective`, `system_prompt`, `tone_style`, `email_sending_mode`, `config_version`, `status` default `"draft"`).
  - `CampaignMember` (`campaign_members` table): links `campaign_id` + `person_id` with email generation/send state.
  - `CampaignExecution` (`campaign_executions` table): tracks n8n outreach generation jobs.
- `apps/api/app/modules/campaigns/`: `router.py`, `schemas.py`, `service.py`, `executions.py`, `send.py`, `snapshot.py`.
- `apps/api/app/modules/leads/`: `router.py`, `schemas.py`, `service.py`.
- `apps/api/alembic/versions/`: `0004_leads.py`, `0005_campaigns.py`, `0006_campaign_config.py`, `0007_campaign_member_emails.py`, `0008_campaign_executions_n8n.py`, `0009_user_email_accounts.py`.
- **Decision:** Leave `campaigns`, `campaign_members`, `campaign_executions`, and `leads` untouched so existing outreach flows and tests keep working with zero regression. Place company discovery under `apps/api/app/modules/leadgen/` (`/api/v1/leadgen`) with its own `leadgen_campaigns` table.

### 2. `companies` table (`apps/api/app/db/models.py`)
Existing columns:
- `id` (PK, integer)
- `name` (`String(255)`, NOT NULL)
- `normalized_name` (`String(255)`, NOT NULL, indexed)
- `domain` (`String(255)`, NOT NULL, UNIQUE)
- `industry` (`String(255)`, nullable)
- Relationships: `jobs` -> `Employment`.

**Decision:** Reuse and **extend** the global `companies` table (do NOT create a second company table):
- Make `domain` nullable (Postgres allows multiple `NULL`s in a unique constraint; SQLite does too) so companies without websites discovered via Google Places / Maps can still be stored and deduped by phone/name+geo.
- Add nullable columns: `phone` (`String(50)`), `address` (`Text`), `city` (`String(120)`), `pincode` (`String(20)`), `lat` (`Float`), `lng` (`Float`), `website` (`String(1024)`), `places_id` (`String(255)`), `places_types` (`JsonType`), `updated_at` (`DateTime(timezone=True)`).
- Add index on `phone` (nullable) to support phone dedupe.
- Link campaigns to global `companies` via `leadgen_campaign_companies(campaign_id, company_id, ...)`.

### 3. Source allowlist / `ingestion/policy.py`
- No `ingestion/policy.py` exists.
- `docs/source-policy.md` is a governance template requiring no unauthorized LinkedIn scraping, login automation, CAPTCHA bypass, or proxy rotation.
- **Decision:** Implement campaign fetch mode directly in `apps/api/app/core/ssrf.py` + `apps/api/app/modules/leadgen/fetcher.py`:
  - Only `http` and `https` schemes allowed.
  - Every URL and redirect hop is resolved and checked against private, loopback, link-local, multicast, reserved, and unspecified IP ranges (`ssrf.py`).
  - Domain blocklist (LinkedIn, Facebook, Justdial, IndiaMART, Wikipedia, etc.) prevents crawling/treating aggregators or social networks as company websites.
  - `robots.txt` respected once per domain and cached.
  - Shared per-domain rate limit (1 req/sec).

### 4. Fetcher (`ingestion/fetcher.py`)
- Does not exist.
- **Decision:** Build `apps/api/app/modules/leadgen/fetcher.py` with:
  - DB-backed cache (`fetch_cache`, 14-day TTL, `fetched_at` index).
  - Global concurrency semaphore (`LEADGEN_FETCH_CONCURRENCY`, default 30) and shared DB-backed per-domain 1 req/sec rate limit (`rate_limits`).
  - `robots.txt` fetch + parse + cache (`robots_cache` or `fetch_cache` entry). Blocked URLs recorded as `robots_blocked`.
  - 10s timeout, 2 MB body cap, `text/html` content-type check, honest `User-Agent` with contact string, manual redirect handling with `ssrf.py` check on every hop.
  - Text extraction via `trafilatura` (optional fallback to `selectolax` or built-in HTML stripper if extras aren't installed), truncated to 24,000 chars.
  - Domains returning `< 300` chars logged for later Playwright fallback.

### 5. Normalizer and Dedup (`ingestion/normalizer.py`, `dedup.py`)
- Do not exist.
- **Decision:** Implement `apps/api/app/modules/leadgen/normalize.py`:
  - Registered domain extraction via `tldextract` (with stdlib fallback if not installed).
  - Phone normalization to E.164 (region `IN`) via `phonenumbers` (with deterministic regex fallback if not installed).
  - Name normalization: lowercase, strip punctuation, strip legal/common suffixes (`pvt ltd`, `private limited`, `llp`, `inc`, `industries`, `enterprises`, etc.).
  - Dedupe order: (1) exact registered domain, (2) exact normalized phone, (3) `token_set_ratio >= 92` (`rapidfuzz` or stdlib fallback) AND (same pincode OR within 500 m via haversine).
  - Merge richest non-empty fields, record every source in `company_sources`.

### 6. Job Queue and Worker Runner (`ingestion/queue.py`, `workers/runner.py`)
- Do not exist (`workers/` only has `README.md` and `__init__.py`).
- **Decision:** Implement `apps/api/app/modules/leadgen/queue.py`:
  - Postgres-backed `leadgen_jobs` table (`id`, `job_type`, `campaign_id`, `payload`, `status`, `dedupe_key`, `attempts`, `max_attempts`, `run_after`, `locked_by`, `locked_at`, `lease_expires_at`, `last_error`, `created_at`, `updated_at`).
  - Single enqueue entrypoint: `enqueue(db, job_type, payload, *, campaign_id=None, run_after=None, dedupe_key=None, max_attempts=3)`.
  - Handler registry by `job_type`.
  - Claiming uses `FOR UPDATE SKIP LOCKED` on Postgres (with safe fallback on SQLite tests) ordered by `run_after` and fair campaign interleaving.
  - Stuck `running` jobs whose `lease_expires_at < now()` are automatically re-queued.
  - Exponential backoff on retries; terminal failures stay queryable in `status='failed'`.
  - Shared DB-backed `rate_limits` table (`key`, `next_allowed_at`, `updated_at`).
  - Job types: `campaign_expand`, `campaign_discover_batch`, `company_enrich`, `fetch_cache_cleanup`.

### 7. Legacy Ollama Code
Found in:
- `apps/api/app/core/config.py` lines 34–37 (`chat_provider`, `ollama_base_url`, `ollama_model`).
- `apps/api/app/modules/chat/providers.py` (`OllamaProvider`, `get_provider`).
- `apps/api/app/modules/chat/schemas.py` lines 145, 147 (`Literal["ollama", "gemini"]`).
- **Decision:** Do NOT modify `modules/chat` today. Leadgen uses a brand new Gemini client in `apps/api/app/modules/leadgen/llm.py`. Record legacy Ollama call sites here for later cleanup. Note that no `search/embeddings.py` or pgvector embedding columns exist in the current models/migrations.

### 8. `modules/discovery/service.py`
- Does not exist.
- **Decision:** Not applicable. Status/progress is exposed cleanly via `GET /api/v1/leadgen/campaigns/{id}` and `GET /api/v1/leadgen/queue/stats`.

### 9. Config (`apps/api/app/core/config.py`)
Existing Gemini setting: `gemini_api_key: str = ""` (already present!).
New settings to add:
- `google_places_api_key: str = ""`
- `serper_api_key: str = ""`
- `leadgen_max_seeds: int = 150`
- `leadgen_grid_step_km: float = 8.0`
- `leadgen_grid_radius_km: float = 25.0`
- `leadgen_fetch_concurrency: int = 30`
- `leadgen_llm_model_cheap: str = "gemini-2.5-flash"`
- `leadgen_llm_model_smart: str = "gemini-2.5-pro"`
- `leadgen_llm_concurrency: int = 10`
- `leadgen_fetch_user_agent: str = "PeopleGraphLeadgenBot/1.0 (+https://example.com/bot)"`
- `leadgen_max_companies: int = 2000`
- `leadgen_max_llm_tokens: int = 2_000_000`
- `leadgen_max_api_calls: int = 1000`
- `leadgen_enrich_backpressure_limit: int = 500`
- `leadgen_batch_size: int = 20`
- `leadgen_domain_blocklist: str = "..."` (comma-separated list)

---

## Reuse / Extend / New Table

| Area | Action | Existing / Target Path | Notes |
|---|---|---|---|
| `companies` table | **Extend** | `apps/api/app/db/models.py`, `alembic/versions/0010_leadgen_discovery.py` | Make `domain` nullable; add `phone`, `address`, `city`, `pincode`, `lat`, `lng`, `website`, `places_id`, `places_types`, `updated_at` |
| `campaigns` (outreach) | **Reuse (leave untouched)** | `apps/api/app/modules/campaigns/` | Outreach campaigns stay separate from discovery campaigns |
| `auth` dependency | **Reuse** | `apps/api/app/modules/auth/deps.py` | Use `get_current_user` on leadgen routes |
| `config.py` (`GEMINI_API_KEY`) | **Extend** | `apps/api/app/core/config.py` | Add leadgen env vars and defaults |
| `main.py` router registration | **Extend** | `apps/api/app/main.py` | Mount `/api/v1/leadgen` |
| SSRF guard | **New** | `apps/api/app/core/ssrf.py` | Validates schemes + resolves IPs + blocks private/loopback/reserved |
| Prompt sanitizer | **New** | `apps/api/app/core/sanitize.py` | Strips control chars, script/style artifacts, prompt-injection delimiters, truncates |
| Governance suppression list | **New** | `apps/api/app/modules/leadgen/suppression.py` | Lightweight table `suppression_entries` checked before CSV export |
| Postgres job queue & rate limits | **New** | `apps/api/app/modules/leadgen/queue.py` | `leadgen_jobs` (`SKIP LOCKED`, leases, retries, fair claim) + `rate_limits` |
| Gemini structured LLM client | **New** | `apps/api/app/modules/leadgen/llm.py` | `google-genai` async structured output with retries, semaphore, `llm_usage` logging |
| Leadgen pipeline & connectors | **New** | `apps/api/app/modules/leadgen/{expand,geo,normalize,fetcher,classify,saturation,pipeline,router,schemas,service}.py`, `sources/{base,places,serp}.py` | Complete Day 1 company discovery pipeline |
| CLI runner | **New** | `scripts/leadgen_run.py` | Runs `run_campaign` directly without a worker |
| Existing `modules/chat` (Ollama) | **Untouched** | `apps/api/app/modules/chat/providers.py` | Deferred cleanup per `day1.md` |
