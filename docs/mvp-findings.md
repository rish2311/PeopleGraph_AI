# MVP Findings (`docs/mvp-findings.md`)

## What Is Built (Days 1–3)
- **Day 1:** Company discovery (`leadgen_campaigns`, `search_seeds`, `raw_hits`, global `companies` extended, `leadgen_campaign_companies`, `company_sources`, `fetch_cache`, `llm_usage`, `leadgen_jobs`, `rate_limits`, `suppression_entries`) with Gemini expansion, Places + Serper connectors, dedupe, SSRF-guarded fetcher, classification, and concurrent-safe Postgres queue.
- **Day 2:** Decision-maker discovery (`campaign_contacts`, `contact_runs`) with website candidate page selection, obfuscated/Cloudflare email decoding, verbatim evidence validation, Serper snippet discovery (no LinkedIn scraping), same-company gate, role matching/ranking, email pattern inference + MX check, and company-level fallback.
- **Day 3:** End-to-end UI & hardening:
  - Free-text prompt parser (`intent.py`) with `422` clarification flow and default role fallback.
  - Leads view API (`/leads`, `/leads/summary`, single & bulk review), progress polling (`/progress`), cancellation (`/cancel`), and campaign history (`/campaigns`).
  - Injection-safe Excel (`.xlsx`, 4 sheets: `Leads`, `Companies`, `Contacts`, `Summary` with hyperlinks & styling) and CSV exports matching active filters.
  - Next.js `/discover` page (`apps/web/src/app/discover/page.tsx`) linked in `AppShell` sidebar with URL reload persistence, 3 s polling, filter bar, expandable evidence drawer, approve/reject review actions, and download buttons.
  - Operations runbook (`docs/leadgen-runbook.md`).

## Known Bottlenecks & Top Next Improvements
1. **Async event loop blocking in inline CLI runs:** SQLAlchemy I/O, `socket.getaddrinfo()`, and `trafilatura.extract()` run synchronously on the event loop; wrap in `asyncio.to_thread()` or run multiple `scripts/leadgen_worker.py` processes for production throughput.
2. **Real-world benchmark pending:** Run two prompts from `/discover` (`Engineering colleges in Karnataka` and `Manufacturing in Bangalore`), have a colleague review 30–50 leads each with Approve/Reject, and record runtime, precision, coverage, cost per 100 leads, and comparison against Grok here.
3. **Future backlog:** SMTP/phone verification, scheduled freshness re-checks, CRM exports, Playwright fallback for JS-heavy domains, and directory crawler.
