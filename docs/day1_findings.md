# Day 1 Findings (`docs/day1_findings.md`)

## Summary of Implementation
Implemented the Day 1 Company Discovery pipeline from `day1.md`, adapted to the actual repository structure documented in [leadgen-audit.md](file:///Users/creware/Desktop/Next%20learning/ai_project/main/PeopleGraph_AI/docs/leadgen-audit.md):

- **Core safety helpers:**
  - `apps/api/app/core/ssrf.py`: blocks non-http(s) schemes, localhost/internal hosts, embedded credentials, and private/loopback/link-local/reserved IPs on every URL and redirect hop.
  - `apps/api/app/core/sanitize.py`: strips control chars, prompt-injection delimiters/tags, and truncates untrusted web/search text before LLM prompts.
- **Database & migration:**
  - Extended global `companies` (nullable `domain` keeping uniqueness, plus `phone`, `address`, `city`, `pincode`, `lat`, `lng`, `website`, `places_id`, `places_types`, `updated_at`).
  - Added `leadgen_campaigns`, `search_seeds`, `raw_hits`, `leadgen_campaign_companies`, `company_sources`, `fetch_cache`, `llm_usage`, `leadgen_jobs`, `rate_limits`, `suppression_entries` in `apps/api/app/db/models.py` and `apps/api/alembic/versions/0010_leadgen_discovery.py`.
- **Leadgen module (`apps/api/app/modules/leadgen/`):**
  - `llm.py`: Gemini structured output client (`google-genai` async SDK, global semaphore, JSON retries, exponential backoff, `llm_usage` token logging). Independent of legacy Ollama chat code.
  - `expand.py`: industry-agnostic query expansion (`Expansion` schema) and seed generation (area-first priority ordering).
  - `geo.py`: Places Text Search + Nominatim geocoding, radius grid generation, out-of-bbox filtering, haversine distance.
  - `sources/places.py` & `sources/serp.py`: Google Places (New) Text Search + Serper web/maps connectors with retries and provenance.
  - `normalize.py`: domain extraction, blocklist filtering (saving directories as `directory_candidate`), E.164 phone normalization, legal-suffix stripping, and dedupe (domain -> phone -> token_set_ratio >= 92 + same pincode/500 m).
  - `fetcher.py`: DB-backed 14-day cache, per-domain shared rate limit, `robots.txt` cache, 10 s timeout, 2 MB cap, HTML-only check, SSRF validation on every redirect hop, `trafilatura`/`selectolax`/stdlib HTML text extraction capped at 24k chars.
  - `classify.py`: Gemini `cheap` tier classification, prefilter for obvious rejects, `accepted`/`candidate`/`rejected` gating.
  - `saturation.py`: stops discovery when new-company rate stays `< 5%` for 3 consecutive batches.
  - `queue.py`: Postgres-backed job queue (`enqueue`, `claim_next_job` with `FOR UPDATE SKIP LOCKED`, expired lease reclaim, exponential backoff, `dedupe_key`, `queue_stats`) + shared `rate_limits` table.
  - `pipeline.py`: inline `run_campaign` and registered async job handlers (`campaign_expand`, `campaign_discover_batch`, `company_enrich`, `fetch_cache_cleanup`) with backpressure and cost guards.
  - `suppression.py`: governance suppression list check excluded from CSV export.
  - `router.py` / `schemas.py` / `service.py`: mounted at `/api/v1/leadgen` in `apps/api/app/main.py`.
- **CLI runners:**
  - `scripts/leadgen_run.py`: runs a campaign inline without a worker and optionally exports CSV.
  - `scripts/leadgen_worker.py`: concurrent-safe Postgres job worker process.

## Verification Status
- **Automated tests:** Unit and API tests in `apps/api/tests/test_leadgen.py` alongside the existing 74 API tests run via SQLite in-memory (no network/keys required).
- **Live campaign runs (pending credentials & Postgres):**
  - `GEMINI_API_KEY`, `GOOGLE_PLACES_API_KEY`, `SERPER_API_KEY`, and a running PostgreSQL database are not configured in this workspace (`.env` files do not exist).
  - Once configured, install the new dependencies and run migrations + two diverse campaigns:
    ```bash
    cd apps/api
    pip install -r requirements.txt
    alembic upgrade head
    cd ../..
    python3 scripts/leadgen_run.py --industry "Manufacturing" --location "Bangalore" --role "Plant Head" --export mfg_blr.csv
    python3 scripts/leadgen_run.py --industry "Engineering colleges" --location "Karnataka" --role "Principal" --export eng_ka.csv
    ```
  - Record yield per source, failure modes, hand-labeled accuracy (30 accepted / 30 rejected), runtime, and cost per 100 companies here after those live runs.

## Notes & Follow-ups for Day 2
- `role_synonyms` and `directories_and_associations` are persisted in `leadgen_campaigns.config["expansion"]`.
- Directory/aggregator URLs from SERP are stored in `company_sources` with `source='directory_candidate'`.
- Domains returning `< 300` chars are logged for a future Playwright fallback.
- `fetch_cache` stores extracted homepage text (14-day TTL) ready for reuse by the Day 2 contact crawler.
- `scripts/generate_contracts.py` does not exist in this repo; OpenAPI schema is exposed live at `/openapi.json`.
- Legal review reminder: verify Google Places content storage terms beyond `place_id` before production use.
