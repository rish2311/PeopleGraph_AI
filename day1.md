# Day 1 Plan (v2): Lead Generation, Company Discovery, inside the existing PeopleGraph_AI monorepo

## Goal for end of day
Given a campaign `{industry, location, decision_maker_role}`, the system discovers, dedupes and classifies **several hundred companies**, stores them with provenance, and exports them to CSV. **No contact/decision-maker work today (Day 2).**

Done = one API call (or a CLI script) turns "Manufacturing / Bangalore" into 300+ unique, classified companies, and a second, different campaign (e.g. Engineering colleges / Karnataka) works with no code changes.

## Ground rules (read first)
- **Extend, don't duplicate.** The repo already has `modules/ingestion` (fetcher, ssrf, policy, normalizer, dedup, persister, queue), `modules/discovery` (bounded live discovery + SSE), `modules/ai/ollama_client.py` (legacy Ollama code that is being replaced by Gemini; do not build on it), `core/sanitize.py`, `workers/runner.py` (Postgres-backed jobs) and a `modules/governance` suppression/privacy flow. Reuse them wherever they fit. Create new code only for what is missing.
- **Follow the existing patterns:** feature module with `router.py` + service + schemas, Alembic migration `0005_*`, tests in `apps/api/tests/`, run `scripts/generate_contracts.py` after any API change so `packages/contracts` stays in sync.
- **Jobs run through the existing Postgres-backed queue and `workers/runner.py`**, not a new broker. Pipeline functions must be plain async functions callable without the worker (for CLI and tests); the job handler is a thin wrapper.
- **Do not bypass `ssrf.py`.** Lead discovery fetches arbitrary company domains, which is exactly where SSRF protection matters.
- **Respect governance.** Anything stored about companies/people must be compatible with `docs/source-policy.md` and the suppression list in `modules/governance`. Read both before coding.
- **No frontend work today.** Use `/docs` (Swagger) and the CLI script.

---

## Task 0: Audit existing code (45 min). Do this before writing anything
Write findings to `docs/leadgen-audit.md` (short). The agent must answer, with file paths:

1. **Campaign/lead code that already exists:** grep for `campaign`, `lead`, `Lead`, `Campaign` in `apps/api/app`, `db/models.py`, `alembic/versions`, `apps/web/src`. What models, routes, and statuses exist? What is reusable as is?
2. **`db/models.py`:** is there a `companies` table? What are its columns and unique keys? Decision rule: **companies should be global (unique by registered domain), linked to campaigns via a join table** (`campaign_companies`), so the same company is not duplicated across campaigns. If the existing `companies` table can't support that, extend it with a migration; do not create a second company table.
3. **`ingestion/policy.py`:** how does the source allowlist work? Discovered company sites are not on a fixed allowlist, so define a "campaign fetch mode" (e.g. any public http(s) domain that passes `ssrf.py`, subject to robots.txt and rate limits) without weakening the allowlist for the existing ingestion flow. Document the decision.
4. **`ingestion/fetcher.py`:** does it have caching, per-domain rate limiting, robots.txt handling, size/time limits, text extraction? List what's missing; add only the missing parts (Task 6).
5. **`ingestion/normalizer.py` and `dedup.py`:** what do they normalize/dedupe (people? companies?) and can they be reused for company dedupe by domain/name/phone?
6. **`ingestion/queue.py` + `workers/runner.py`:** how are job types registered, retried, and how is progress reported? Where do you add a `campaign_discover` job type?
7. **Legacy Ollama code (`ai/ollama_client.py`, `ai/rag.py`, `ai/query_parser.py`, `search/embeddings.py`):** the project is moving to Gemini. List every call site of the Ollama client. Pay special attention to `search/embeddings.py`: existing pgvector columns were filled with Ollama embeddings, and switching embedding model changes vector dimensions. **Do not touch chat/RAG/embeddings today.** Leadgen uses a new Gemini client only (Task 2). Record the old call sites in the audit as a later cleanup item.
8. **`modules/discovery/service.py`:** what does "bounded live discovery" do today? Can its SSE progress pattern be reused for campaign progress?
9. **`core/config.py`:** which settings and env vars exist; list the new ones needed (Task 1).

**Accept:** `docs/leadgen-audit.md` exists and ends with a "Reuse / Extend / New" table. Do not proceed without it. If something here contradicts this plan, the audit wins; note the deviation.

## Task 1: Config, migration, module skeleton (1 hr)
1. New env vars in `core/config.py` and `.env.example`: `GOOGLE_PLACES_API_KEY`, `SERPER_API_KEY`, `LEADGEN_MAX_SEEDS` (default 150), `LEADGEN_GRID_STEP_KM`, `LEADGEN_GRID_RADIUS_KM`, `LEADGEN_FETCH_CONCURRENCY` (30), `GEMINI_API_KEY`, `LEADGEN_LLM_MODEL_CHEAP` (a Flash-class model), `LEADGEN_LLM_MODEL_SMART` (a Pro-class model), `LEADGEN_LLM_CONCURRENCY` (default 10). Check Google's docs for the current model names; do not hardcode them.
2. Alembic `0005_leadgen_discovery.py`. Create or extend only what the audit says is missing. Target shape:
```
campaigns(id, industry, location, role, status, config jsonb, summary jsonb,
          created_by, created_at, finished_at)                 # extend if it exists
search_seeds(id, campaign_id, kind, query, sub_segment, lat, lng, radius_m,
             status, result_count, new_company_count, error, created_at)
raw_hits(id, campaign_id, seed_id, source, name, address, phone, website,
         lat, lng, external_id, payload jsonb, created_at)
companies(...)                       # global; unique(domain) where domain is not null; extend if it exists
campaign_companies(campaign_id, company_id, status, is_company, matches_industry,
                   location_ok, confidence, sub_segment, summary, created_at,
                   primary key (campaign_id, company_id))
company_sources(id, company_id, campaign_id, source, url, seed_id, fetched_at)
fetch_cache(url pk, final_url, status, content_type, text_content, fetched_at, error)  # only if the fetcher has none
llm_usage(id, campaign_id, step, model, input_tokens, output_tokens, created_at)       # only if missing
```
Rules: provenance on every record (`company_sources`); `fetched_at` everywhere; status enums as in Task 8.
3. New module `apps/api/app/modules/leadgen/` with: `router.py`, `service.py`, `schemas.py`, `expand.py`, `geo.py`, `sources/{base,places,serp}.py`, `normalize.py`, `classify.py`, `saturation.py`, `pipeline.py`. Register the router under `/api/v1/leadgen` in `main.py`. If a campaigns module already exists, put this inside it instead.

**Accept:** `alembic upgrade head` works on a fresh DB and on the existing dev DB; app boots; existing tests still pass.

## Task 2: Structured LLM calls with Gemini (45 min)
1. Create `modules/leadgen/llm.py` (new file, independent of the Ollama code) with `async structured(prompt, schema: type[BaseModel], tier, campaign_id, step)`:
   - Use the official `google-genai` SDK: `client.aio.models.generate_content(model=..., contents=prompt, config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema, temperature=0))`, then validate with `schema.model_validate_json(response.text)` (or use `response.parsed`).
   - Keep schemas simple (flat fields, lists, `Literal`/enums, optionals). Gemini supports only a subset of JSON schema, so avoid complex unions and deeply nested models.
   - Retry up to 2 times on invalid JSON; use `tenacity` backoff on 429/5xx.
   - A global `asyncio.Semaphore(LEADGEN_LLM_CONCURRENCY)` guards all calls. The free tier has low rate limits, so use a paid-tier API key for real runs.
   - Log `usage_metadata` (prompt and output token counts) to `llm_usage`.
   - Verify SDK usage and parameter names against Google's current docs before coding.
2. All homepage/search text passes through `core/sanitize.py` before it reaches a prompt (page text is untrusted: prompt-injection risk).
3. `tier="cheap"` / `"smart"` map to the two model env vars. **Quality gate:** if Task 8's accuracy check fails with the cheap model, point `LEADGEN_LLM_MODEL_CHEAP` at the smart one for classification and compare cost; do not change call sites.

**Accept:** a test calls `structured()` with a toy schema and gets valid output.

## Task 3: Query expansion (1 hr)
`modules/leadgen/expand.py`. One `"smart"` call per campaign.
```python
class Expansion(BaseModel):
    sub_segments: list[str]                    # 15-40 company types within the industry
    synonyms: list[str]                        # words companies use for themselves
    areas: list[str]                           # real neighbourhoods/industrial/business clusters inside the location
    directories_and_associations: list[str]   # stored for Day 3, not crawled today
    role_synonyms: list[str]                   # titles equivalent to the target role; stored for Day 2
```
Prompt rules (store prompts as constants in `expand.py`): industry-agnostic, no hardcoded industries; areas must be real and prefer clusters where this industry concentrates (e.g. for manufacturing in Bangalore: Peenya, Bommasandra, Jigani, Hoskote...).

Seeds built from it:
- **serp:** `"{sub_segment} {synonym} in {area}"` sampled up to `LEADGEN_MAX_SEEDS`, plus `"{sub_segment} companies in {location}"` for every sub-segment.
- **places:** sub_segment keyword x geo points from Task 4.
Persist the expansion into `campaigns.config`, seeds into `search_seeds`.

**Accept:** Manufacturing + Bangalore creates 100-300 seeds; 20 random seeds look sensible.

## Task 4: Geocoding and tiling (45 min)
`modules/leadgen/geo.py`: `geocode(location)` (Places Text Search, cached; Nominatim as fallback), `make_grid(center, radius_km, step_km)`, and geocode each LLM `area` as a priority point (drop any that land outside the bbox and log them).

**Accept:** unit test: grid points within radius; out-of-bbox areas dropped.

## Task 5: Source connectors (2 hr)
`sources/base.py`: `RawHit` (source, name, address, phone, website, lat, lng, external_id, payload) and a `Source` protocol `run(seed) -> list[RawHit]`.

**Places (New)** `sources/places.py`: `POST https://places.googleapis.com/v1/places:searchText`, headers `X-Goog-Api-Key` and `X-Goog-FieldMask: places.id,places.displayName,places.formattedAddress,places.websiteUri,places.nationalPhoneNumber,places.location,places.types,nextPageToken`; body with `textQuery`, `pageSize: 20`, `locationBias.circle`; follow `nextPageToken` up to 2 more pages; semaphore of 10; backoff on 429. **Verify request/field names against current Google docs before coding.** Google restricts storing Places content beyond `place_id`; store what is needed and flag this for legal review.

**Serper** `sources/serp.py`: web `POST https://google.serper.dev/search` (`X-API-KEY`, `{"q","gl":"in","num":10,"page":n}`, pages 1-3) and maps `POST https://google.serper.dev/maps` for the same seeds. Maintain an aggregator/social blocklist in config (linkedin, facebook, justdial, indiamart, wikipedia, etc.): never treat these as a company website; save aggregator/directory URLs as `company_sources` with `source='directory_candidate'` for Day 3. **Verify against Serper's current docs.**

Skip OSM Overpass unless everything else is done.

**Accept:** a script runs 3 seeds per source, prints counts and 5 sample hits each; seeds get `status` and `result_count`.

## Task 6: Normalize and dedupe (1 hr)
`modules/leadgen/normalize.py`, reusing `ingestion/normalizer.py`/`dedup.py` where they fit.
1. Registered domain via `tldextract` (strip `www`, ignore blocklisted domains).
2. Phones to E.164 with `phonenumbers` (region IN).
3. Name normalization: lowercase; strip `pvt ltd`, `private limited`, `llp`, `inc`, `industries`, `enterprises`, punctuation.
4. Dedupe order: same domain; else same normalized phone; else `rapidfuzz.token_set_ratio >= 92` AND same pincode or within 500 m.
5. Merge: keep richest fields, append all sources to `company_sources`, upsert into global `companies` and link via `campaign_companies`.
6. Write `new_company_count` per seed.

**Accept:** tests: "ABC Industries Pvt Ltd" merges with "A.B.C. Industries Private Limited"; two different companies on the same industrial estate do not merge.

## Task 7: Fetcher additions, only what the audit found missing (1 hr)
Extend `ingestion/fetcher.py` or wrap it in `leadgen`; do not fork it.
- DB-backed cache (`fetch_cache`, 14-day TTL).
- Per-domain 1 req/sec limit; global concurrency `LEADGEN_FETCH_CONCURRENCY`.
- robots.txt checked once per domain and cached; blocked paths recorded as `robots_blocked`.
- 10 s timeout, 2 MB cap, `text/html` only, honest User-Agent with a contact string, `ssrf.py` check on every URL and redirect hop.
- Text extraction with `trafilatura` (fall back to `selectolax`), truncated to about 24k chars.
- Log domains returning under 300 chars (probably JS-rendered) for a later Playwright fallback. Don't add Playwright today.
- Failures keep the company; it is classified from name, address and Places types only.

**Accept:** 50 domains fetch with more than 80% success; a rerun hits no network.

## Task 8: Classification (1 hr)
`modules/leadgen/classify.py`, `"cheap"` tier, one call per company, 20 concurrent.
```python
class Classification(BaseModel):
    is_company: bool
    matches_industry: bool
    location_ok: bool
    sub_segment: str | None
    one_line_summary: str      # <= 25 words
    confidence: float          # 0-1
```
Inputs: campaign industry and location, company name, address, Places types, sanitized homepage text if any. Rules: `accepted` if all three flags are true and confidence >= 0.6; `rejected` if clearly not; otherwise `candidate` (kept in export with a flag). Skip the LLM for obvious rejects (blocklisted domain, empty name). Prompt must say: "If the text doesn't say, answer false / low confidence. Do not guess."

**Accept:** hand-label 30 random companies; at least 85% agreement on accept/reject. Record disagreements and tune the prompt (or the model, per Task 2).

## Task 9: Pipeline, saturation, job handler (1 hr)
`pipeline.py` + `saturation.py`:
```
run_campaign(campaign_id):
  expand -> seeds
  for batches of 20 seeds (area points first, then tiles):
      run sources -> raw_hits -> normalize/dedupe -> new companies
      fetch + classify new companies
      new_company_rate = new / unique_seen; stop when < 5% for 3 consecutive batches
  write campaigns.summary: seeds run, raw hits, unique companies, accepted/candidate/rejected,
  per-source yield, token usage, stop reason
```
### Job split (the pseudo-code above is the logic; run it as these job types, not one long job)
1. `campaign_expand` (once per campaign): LLM expansion, geo tiles, writes seeds, then enqueues the first `campaign_discover_batch`.
2. `campaign_discover_batch` (payload: campaign_id, seed_ids[20]): runs sources, writes raw_hits, dedupes and upserts companies, enqueues one `company_enrich` per NEW company, updates seed stats, then does the saturation check and either enqueues the next batch or marks discovery finished.
3. `company_enrich` (payload: campaign_id, company_id): fetch homepage, classify, write `campaign_companies`. When the last enrich job for a finished campaign completes, set `campaigns.status = done` and write the summary (use a counter or a count query, not an in-memory flag).
Day 2 adds `contact_find` (one job per accepted company) the same way.

### Scale-ready rules (the MVP must follow these so it can grow without a rewrite)
- **Queue abstraction:** all code enqueues through ONE function, `enqueue(job_type, payload, run_after=None, dedupe_key=None)`, and handlers are registered by name. Nothing else knows the queue is Postgres. This lets you swap in RabbitMQ, Celery/Dramatiq/arq, or Temporal later by changing one module.
- **Idempotent handlers:** every job can run twice safely. Use `dedupe_key` (e.g. `enrich:{campaign_id}:{company_id}`), upserts with unique constraints (`companies.domain`, `campaign_companies` PK), and skip seeds already `done`.
- **Concurrent-safe claiming:** the runner must claim jobs with `FOR UPDATE SKIP LOCKED` (verify in the audit) so N runner processes never take the same job. Test by running 3 runners at once.
- **Retries and dead letters:** max attempts per job type with exponential backoff; after the max, mark `failed` with the error and keep it queryable. Jobs stuck in `running` past a timeout are re-queued (lease/heartbeat).
- **Shared rate limits, not per-process:** per-domain fetch limits and per-API (Places, Serper, Gemini) quotas must hold across ALL runner processes. Keep the limiter state in the database (a small `rate_limits` table with next-allowed timestamp, updated atomically) now; it can move to Redis later. An in-memory dict only works with one process and will break the moment you add a second.
- **Backpressure:** cap queued `company_enrich` jobs per campaign (for example, pause enqueuing batches if more than 500 are pending) so a huge campaign doesn't starve other campaigns. Claim jobs fairly across campaigns (order by `run_after`, then campaign round-robin).
- **Cost guards per campaign:** `max_seeds`, `max_companies`, `max_llm_tokens`, `max_api_calls` in `campaigns.config`; the pipeline stops with `stop_reason` when one is hit.
- **Storage growth:** keep `fetch_cache.text_content` bounded (24k chars) and add a `fetched_at` index plus a cleanup job; plan to move page bodies to object storage later.
- **Observability:** structured logs with `campaign_id`, `job_id`, `job_type`; a `GET /api/v1/leadgen/queue/stats` endpoint (pending/running/failed by job type); `llm_usage` and API-call counts per campaign.

Reuse the discovery module's SSE pattern for progress if the audit says it fits.

**Accept (added):** running 3 runner processes against one campaign gives the same final company count as running 1, with no duplicate companies and no job claimed twice; killing a runner mid-batch does not lose or duplicate work.

**Accept:** an end-to-end run finishes and stops by saturation, not by crashing.

## Task 10: API, CSV, CLI (45 min)
Under `/api/v1/leadgen`:
- `POST /campaigns` (industry, location, role) creates the campaign and enqueues the job. If campaign routes already exist, extend them.
- `GET /campaigns/{id}` returns status and summary.
- `GET /campaigns/{id}/companies?status=&limit=&offset=`
- `GET /campaigns/{id}/export.csv`: name, domain, address, phone, sub_segment, summary, status, confidence, source_urls, fetched_at.
- `scripts/leadgen_run.py` runs `run_campaign` directly without the worker.
- Filter out anything on the governance suppression list before export. Apply the same auth/rate-limit dependencies as other routers.
- Run `scripts/generate_contracts.py`.

## Task 11: Tests and verification run (1 hr)
1. `apps/api/tests/test_leadgen.py`: unit tests for expansion schema handling, geo, normalize/dedupe, classifier gating (mock the LLM and HTTP sources).
2. Real run: Manufacturing + Bangalore, then a very different campaign (Engineering colleges + Karnataka or Hospitals + Mysuru) **with no code changes in between**; fix only prompts/config.
3. Spot-check 30 accepted and 30 rejected companies by hand.
4. Write `docs/day1_findings.md`: yield per source, failure modes, cost per 100 companies, time per campaign.
5. Existing tests (`test_phase1..3`) must still pass.

## Time budget
| Block | Tasks | Time |
|---|---|---|
| Morning | 0, 1, 2, 3 | ~3.5 hr |
| Midday | 4, 5, 6 | ~3.75 hr |
| Afternoon | 7, 8 | ~2 hr |
| Evening | 9, 10, 11 | ~2.75 hr |

If behind: cap seeds at 100, drop Serper Maps and OSM, keep Places + Serper web. Never skip the audit, dedupe, caching, provenance, or the SSRF guard.

## Definition of done
- [ ] `docs/leadgen-audit.md` written, and the plan adjusted to it
- [ ] Two different campaigns, no code changes between them, each 200+ unique companies
- [ ] 85%+ classifier agreement with hand labels
- [ ] Every company has at least one `company_sources` row
- [ ] Companies are global (unique by domain) and linked to campaigns
- [ ] `ssrf.py` applied to every fetch; robots.txt and per-domain rate limit respected
- [ ] Suppressed entries excluded from export
- [ ] Existing tests pass; contracts regenerated
- [ ] `docs/day1_findings.md` written, with cost per 100 companies

## Handoff to Day 2
Stored but unused today: `role_synonyms`, `directories_and_associations`, directory URLs from SERP, JS-heavy domain list, and `fetch_cache` (the website contact crawler reuses it).