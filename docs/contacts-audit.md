# Day 2 Contacts Audit (`docs/contacts-audit.md`)

## 1. Existing `people` model and `modules/people`
- `apps/api/app/db/models.py`:
  - `Person` (`people`): `id`, `full_name`, `normalized_name`, `headline`, `location`, `email`, `phone`, `summary`.
  - `Employment` (`employment_history`): links `person_id` + `company_id`, `title`, `status`.
  - `SourceObservation` (`source_observations`): `person_id`, `source_type`, `source_reference`.
- `apps/api/app/modules/people/router.py`: read-only search/detail endpoints (`GET /api/v1/people`, `GET /api/v1/people/{person_id}`).
- **Decision:** Keep `people` clean for verified directory individuals and add **`campaign_contacts`** with a nullable `person_id` FK (`ForeignKey("people.id", ondelete="SET NULL")`). Company-level fallbacks and unverified/candidate web extractions stay in `campaign_contacts` without polluting the global `people` directory; when a named contact is linked or promoted later, `person_id` connects them seamlessly.

## 2. What Day 1 produced
- `leadgen_campaign_companies.status = 'accepted'` marks target companies ready for `contact_find`.
- `leadgen_campaigns.config["expansion"]["role_synonyms"]` stores role synonyms generated during expansion.
- `fetch_cache` stores cached HTML text (14-day TTL) with `url`, `final_url`, `status`, `content_type`, `text_content`, `fetched_at`, `error`.
- `company_sources` stores `source='directory_candidate'` URLs (IndiaMART, TradeIndia, etc.) and company provenance URLs.
- Low-text (`< 300` chars) JS-heavy domains are logged by `fetcher.py`; Day 2 will also record them in a persistent `js_heavy_domains` list on the company's campaign metadata / `contact_runs` or log.

## 3. Fetcher reuse (`apps/api/app/modules/leadgen/fetcher.py`)
- Exposes `async fetch_url(url, *, db=None, resolve_dns=True, bypass_cache=False) -> FetchResult` which already enforces:
  - `core/ssrf.py` on every URL and redirect hop
  - DB-backed 14-day `fetch_cache`
  - Shared DB-backed per-domain rate limit (`rate_limits`, 1 req/sec)
  - `robots.txt` cache
  - 10s timeout, 2 MB cap, HTML-only check, 24k char extraction
- **Decision:** Reuse `fetch_url()` directly for every page fetch in Day 2. Add a small helper `fetch_raw_html()` in `fetcher.py` (using the same SSRF + rate-limit + robots checks) only for parsing homepage `<a href>` links, `data-cfemail`, `mailto:`, and `sitemap.xml` discovery before extraction.

## 4. Governance / Suppression (`apps/api/app/modules/leadgen/suppression.py`)
- Table `suppression_entries` supports `kind` in `("domain", "phone", "company_name")`.
- **Decision:** Extend `suppression.py` with `is_contact_suppressed(db, *, company, email=None, phone=None, name=None)` and support `kind="email"` and `kind="person_name"` so suppressed contacts are dropped **before storage** and **before export**.

## 5. Alembic head
- Current head is `0010_leadgen_discovery`. New migration will be `0011_leadgen_contacts.py`.

---

## Reuse / Extend / New Table

| Area | Action | Path | Notes |
|---|---|---|---|
| `people` / `employment_history` | **Reuse (referenced via nullable FK)** | `apps/api/app/db/models.py` | Avoid polluting global directory with raw candidates |
| `leadgen_campaigns` / `leadgen_campaign_companies` | **Reuse** | `apps/api/app/db/models.py` | Reads `accepted` companies and `role_synonyms` |
| `fetch_url` & `fetch_cache` | **Extend** | `apps/api/app/modules/leadgen/fetcher.py` | Add `fetch_raw_html()` sharing SSRF/robots/rate-limit |
| `suppression.py` | **Extend** | `apps/api/app/modules/leadgen/suppression.py` | Add `is_contact_suppressed()` checked pre-storage & pre-export |
| `llm.py` (`structured()`) | **Reuse** | `apps/api/app/modules/leadgen/llm.py` | Gemini cheap/smart tier calls + `llm_usage` |
| `queue.py` (`enqueue()`) | **Reuse** | `apps/api/app/modules/leadgen/queue.py` | Register `contact_find` handler |
| `campaign_contacts` & `contact_runs` | **New** | `apps/api/app/db/models.py`, `alembic/versions/0011_leadgen_contacts.py` | Idempotent unique key `(campaign_id, company_id, name_key, source_url)` |
| `contacts/` subpackage | **New** | `apps/api/app/modules/leadgen/contacts/{__init__,pages,extract,serp_people,secondary,rank,emails,fallback,pipeline}.py` | Modular Day 2 pipeline |
| `config.py` | **Extend** | `apps/api/app/core/config.py` | Add `max_contact_api_calls`, `max_contact_tokens`, seniority weights |
| Evaluation script | **New** | `evaluation/leadgen_contacts_eval.py` | 50-company precision/coverage/cost evaluator |
