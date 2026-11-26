# This is a people search application

PeopleGraph AI — Phase-by-Phase Implementation Plan
Nov 26, 2026 · @Rishabh Mehrotra
This plan originally sequenced PeopleGraph AI around three challenges: data acquisition, search infrastructure, and AI intelligence, using a paid stack (OpenAI, AWS, licensed enrichment APIs). A V3 proposal reworks this into a zero-paid-service, open-source-first architecture — Ollama for local inference, Sentence Transformers for embeddings, self-hosted PostgreSQL + pgvector, Common Crawl plus manually curated public sources instead of licensed enrichment APIs — while keeping the same phase structure. This revision folds the zero-cost stack into each phase below, and a dedicated critical review of V3's own assumptions follows the phase-by-phase plan, since a few of its claims need qualifying before they're treated as settled.
Phase 0 — Foundations & Source Validation (Week 1, Days 1–3)
The legal/ToS gate from the original plan now doubles as a technical feasibility gate: before any application code is written, prove that free, permitted sources can produce real, usable records at all — this is the single biggest risk to the whole project.
Task
What it covers
Output
Monorepo + contracts
Next.js, FastAPI, shared API types
Running local dev environment
Local AI stack
Install Ollama + a small quantized instruction model; install Sentence Transformers (all-MiniLM-L6-v2)
Local inference works offline, no API key
Database
PostgreSQL + pgvector via Docker Compose
Local Postgres with vector extension enabled
Source selection
5–10 test companies; identify official team/leadership/engineering-blog pages, conference speaker pages, press releases for each
Source allowlist
Permission check
robots.txt, ToS, and reuse terms for every candidate source; explicit exclusion of LinkedIn scraping, logged-in automation, CAPTCHA bypass and proxy rotation
Written allow/deny list per source
Extraction prototype
Small script pulling 50–100 real records from the approved sources
Working proof of concept
Exit criteria (hard gate, not a suggestion): every retained record has usable source evidence and permitted storage/reuse. If this fails on the first 5–10 companies, stop expanding ingestion and pivot the MVP toward verified user-imported datasets rather than live discovery — don't discover this limitation after Phase 2 is built.
Also avoid Google's Custom Search JSON API as a new project's foundation; it is closed to new customers, so search-API discovery needs a different provider or should stay manual for now.
Phase 1 — Database Design & Backend Foundation (Week 1–2)
Same principle as before — field-level provenance, employment history kept separate from the person record — with added tables for governance and job tracking that the zero-cost pipeline needs.
Table
Purpose
companies / company_aliases
Organization identity, including alternate names and parent orgs
people / person_identifiers
Current snapshot + permitted external identifiers (never an unlawfully obtained LinkedIn ID)
employment_history, skills, person_skills, education
As before
source_registry
Approved sources and their usage policy — the Phase 0 allowlist, enforced in code, not just in a doc
source_documents / field_observations
Evidence metadata and field-level supporting evidence with version history
profile_embeddings
pgvector column, generated locally
ingestion_jobs / entity_merge_reviews
Job execution state; queued ambiguous-duplicate reviews rather than silent auto-merge
suppression_records
Prevents a removed record from being re-ingested later — required once takedown requests are supported
search_sessions, conversations, chat_messages, saved_searches, usage_events
Chatbot state and product features
Use SQLAlchemy 2.0 + Alembic + Pydantic. Deliverable: FastAPI backend against local PostgreSQL, migrations, seed data, automated tests.
Phase 2 — Free Employee Data Acquisition Pipeline (Weeks 2–3)
Still the highest-risk phase, now built entirely on permitted free sources.
Step
Component
Notes
1. Company discovery
Manually curated domain + alias resolution
Not automated yet; Common Crawl indexes can seed candidate URLs but are archival, not current
2. Source discovery
Official team/leadership pages, engineering blogs, speaker pages, press releases, user-submitted URLs, optional free search quotas
Every source must already be on the Phase 0 allowlist before retrieval
3. Extraction
httpx + BeautifulSoup + trafilatura for static/article content; Playwright only on sources whose terms permit JS automation
Deterministic parsing first; LLM extraction only for fields that can't be parsed reliably
4. Local LLM extraction
Ollama model turns unstructured bios into structured JSON
The model must not infer fields absent from the source text (no invented email, duration, or education) — validate every field against its source
5. Normalization
Titles, seniority, locations, skills, dates to standard forms
e.g. "Sr. SWE" → "Senior Software Engineer"
6. Deduplication
RapidFuzz + PostgreSQL pg_trgm on name/company/history
Auto-merge only on strong evidence; ambiguous matches go to entity_merge_reviews, never silently merged
7. Persist & index
Store record + source reference + observation timestamp + confidence + embeddings
Content hashes + idempotent upserts to avoid reprocessing
8. Scheduled refresh
PostgreSQL-backed job queue for MVP; Celery + Redis only if concurrency later demands it
Rate limiting, bounded retries, timeouts and failure states from day one
Revised dataset target: 100–500 verified, source-backed records across 5–10 companies — down from the original 1,000–5,000 across 50–100. This is not a downgrade of ambition; it's the original plan's own "don't promise full coverage" principle applied honestly to a source set with no licensed enrichment API behind it. Treat the larger number as a later milestone, not an MVP commitment.
Phase 3 — Search Infrastructure (Weeks 3–4)
Unchanged in approach, swapped in implementation: structured filters stay exact-match SQL; semantic search now runs on a locally executed model instead of a hosted embeddings API.
• Structured filters: company, title, department, location, seniority, skills, industry, company size, and experience where dates are verified — plain PostgreSQL.
• Full-text search: PostgreSQL FTS + pg_trgm for fuzzy matching and title variants.
• Semantic search: all-MiniLM-L6-v2 (384-dim, CPU-capable) via Sentence Transformers, stored in pgvector. At a 100–500 record scale this is more for correctness/extensibility than necessity — see the review below on whether it's premature at this size.
• Hybrid ranking: hard SQL filters applied first, then keyword and semantic scores combined via Reciprocal Rank Fusion. Hard constraints are never softened by semantic ranking.
• Independence from AI: the filtered search UI must work completely with local AI inference disabled — this is the fallback path if the LLM is slow, wrong, or unavailable.
Deliverable: a working employee search engine with no LLM dependency, returning source references, confidence, and freshness labels on every result.
Phase 4 — Free AI Chatbot & RAG (Weeks 4–5)
A configurable local model through Ollama, benchmarked rather than assumed.
• Model selection: start with a 3B–4B parameter quantized instruction model that fits a typical 16 GB RAM laptop; benchmark JSON-parsing reliability, tool-call accuracy, latency, and accuracy on real queries before committing — don't pick a model for benchmark prestige.
• Optional fallback: Gemini's free tier for development experiments only, disabled by default in strict local-only mode.
• Query workflow: classify intent → resolve company/person identifiers → extract structured filters → execute SQL/hybrid search → rank semantically only if needed → retrieve supporting evidence → return cited profile cards.
• Tool-based orchestration: explicit internal tools (resolve_company, search_people, semantic_search, get_person_profile, refine_search, discover_people, get_source_evidence, etc.) with fixed, parameterized implementations — no unrestricted AI-generated SQL. Start with straightforward tool calling; introduce LangGraph only when research workflows need branching and checkpointing.
• Conversational state: structured filter state stored separately from message history, supporting add/replace/remove/reset of filters across follow-ups.
Deliverable: a conversational people-search chatbot running entirely on local inference and local embeddings.
Phase 5 — Live Employee Discovery & Frontend (Weeks 5–6)
Gives users the Apollo-like experience of discovering people beyond what's already indexed, without promising coverage it can't deliver.
1.  Resolve the target company and check existing indexed profiles.
2.  Show available results immediately.
3.  Offer external discovery as an explicit, user-triggered action (never silent background scraping of arbitrary companies).
4.  Run a bounded background job against approved sources only.
5.  Extract, validate, and index permitted results; stream new findings via SSE.
6.  Distinguish “no matching records in our database” from “no such employees exist” — this distinction is load-bearing for user trust and should be in the UI copy, not just the API.
Page
Purpose
AI Chat, People Search, Employee/Company Profile
Core discovery surfaces
Discovery Jobs
Progress, partial results, and errors on a live discovery run
Saved Searches, Dashboard, Settings
Supporting product surfaces
Admin
Ingestion jobs, source policy management, data quality
Deliverable: full frontend wired to search, chatbot, and live discovery, with every discovery action auditable against the Phase 0 source allowlist.
Phase 6 — Data Governance, Security & Reliability (Foundational in Week 1, strengthened through Week 7)
Moved earlier than the original plan's Week 4 placement — governance controls bolted on after the fact are routinely incomplete.
• Approved-source registry enforced in code, with collection restrictions per source.
• Field-level provenance on every write; no field without a source_documents/field_observations row.
• Profile correction and removal requests, with suppression_records preventing re-ingestion of a removed record.
• Secure authentication/authorization, request rate limiting, URL validation and SSRF protection on any code that fetches a user- or job-submitted URL.
• Prompt-injection defenses specifically for content pulled from the open web and fed to the LLM — treat every scraped page as untrusted input, not just user chat messages.
• Per-job resource limits, safe exports, database backup/restore.
Hard rule carried through every phase above it: public availability of information is never treated as permission to collect, retain, redistribute, or republish it. Deliverable: an auditable ingestion/search system with enforceable deletion.
Phase 7 — Testing, Deployment & Launch (Weeks 7–8)
• Pytest for backend, Playwright for UI end-to-end; test the full pipeline (company input → discovery → extraction → validation → storage → embeddings → search → chatbot → cited result).
• Also test: ambiguous names, duplicate profiles, missing/conflicting fields, zero-match search, search with AI disabled, local-LLM failures, job restarts, correction/removal requests, prompt injection, rate limits.
• Two deployment environments: (1) fully local via Docker Compose — Postgres, FastAPI, Next.js, Ollama, the definitive zero-paid-service setup; (2) an optional public demo on free-tier static hosting (e.g. Cloudflare Pages) and an eligible free Postgres tier (e.g. Neon Free) — explicitly not a promise of reliable always-on hosting, since free backend compute for FastAPI + Ollama + crawling workers together is the hard part (see the review below).
Deliverable: a tested, reproducible local setup with documented instructions to run the entire stack without paid services.
Phase 8 — Post-MVP Features (After Week 8)
Added only once the dataset is accurate enough to support them.
Feature
Priority
Explainable search
High
Company-to-company employment transitions
High
Organizational structure visualization
Medium
Hiring intelligence from public job postings
Medium
Multi-step AI research reports (the one place an autonomous multi-step agent is justified)
Medium
Team collections
Low
Advanced reranking
Low
Large-scale automated enrichment
Deferred until source access is validated at scale
None of these are essential for the first release; building them earlier risks polishing features on top of an unproven data pipeline.
Review of the Plan (Original Paid-Stack Version)
This review covers the original phase plan; a separate review of the V3 zero-cost revision follows below, since V3 introduces its own new risks worth weighing on their own terms.
Coverage check against the original concept doc: all 11 original sections map onto a phase above — data sources/pipeline, AI/RAG architecture, the 6 core modules, the tech stack, database design, the differentiators, and the 4-week MVP scope. Nothing in the source document was dropped.
Gaps this plan added that the original sketch didn't make explicit: legal review as a hard gate before ingestion design, field-level provenance as an enforced requirement rather than a nice-to-have, a correction/takedown path, explicit cost and rate-limit planning, and team sizing as an unaddressed variable in the 4-week estimate.
Net assessment: the phase order (data acquisition → search → AI) was sound, and Phase 2 (data acquisition) was flagged as the most likely phase to overrun its one-week estimate — which is exactly what the V3 revision below ends up confirming and acting on.
Review of the V3 (Zero-Cost) Proposal
The zero-cost pivot is the right call for a solo/no-budget build, and most of the swaps (Ollama, Sentence Transformers, pg_trgm, PostgreSQL-backed jobs before Celery, moving governance earlier) are genuine improvements, not just cost-cutting. A few of V3's own claims and omissions need qualifying before this plan is final:
1.  Common Crawl is oversold as a discovery source. It's a real, free, massive web archive — but it's archival and crawled on its own schedule, not a live index of current team pages, and parsing its WARC/index format at any useful scale is itself a nontrivial engineering task, not a drop-in replacement for a search API. Treat it as a secondary seed source for Phase 0's prototype, not a primary discovery mechanism the pipeline depends on.
2.  Small local LLMs are riskier for structured extraction than the plan implies. A 3B–4B quantized model is a reasonable cost-free choice, but reliable JSON/tool-call output from models that size is inconsistent in practice — budget real time in Phase 0/4 for prompt engineering and a validation-and-retry loop around every LLM call, not just a one-time benchmark. The plan's instruction not to let the model invent fields is correct and should be enforced in code (schema validation + rejection of unsupported fields), not just in the prompt.
3.  100–500 records across 5–10 companies may be too small to demo as a product, even though it's the right size for a credible, honest MVP. Worth deciding now whether the Phase 0 go/no-go milestone also needs a “is this demoable to a real user” checkpoint, separate from “is this technically sound,” so a technically clean but practically unusable dataset doesn't surprise you at Phase 5.
4.  “Modular now, cloud later” undersells the real migration cost. Swapping local Ollama for a hosted LLM, or local Postgres for managed Postgres, is mostly configuration — but swapping local embeddings generation and the PostgreSQL-backed job queue for a different async job system later is a real rewrite, not a config change. If a move to paid infrastructure is plausible within a year, it's worth designing the job-queue interface (not the embeddings model) to be swappable from day one.
5.  Free-tier hosting risk is understated for the optional public demo. The plan does flag that Cloudflare Workers and Hugging Face Spaces aren't reliable homes for FastAPI + Ollama + crawling workers together, which is correct — but any free-tier choice for Environment 2 (Neon free storage caps, Cloudflare Pages limits, free compute availability) can change or disappear without notice. Environment 2 should be treated as a nice-to-have demo, never a commitment to users that the system stays reachable.
6.  Entity resolution with fuzzy matching on unverified identifiers raises a real privacy risk, not just a data-quality one. Merging two people's employment histories incorrectly isn't just a bad record — it's misattributing one person's professional history to another, named person. “Queue ambiguous matches for review” is the right instinct; it should be a hard rule (no auto-merge below a defined confidence threshold), not a best effort, given Phase 6's correction/removal commitments would otherwise need to unwind bad merges after the fact.
Net assessment: V3 is a credible way to build and demo PeopleGraph AI with zero paid services, and it's honest in ways the original plan wasn't (explicit non-coverage, revised dataset targets, governance moved earlier). The items above are refinements, not blockers — the one worth resolving before finalizing the 8-week timeline is #1 and #2 together: run the Phase 0 prototype against real Common Crawl data and a real small local model first, since both are unproven assumptions the rest of the schedule depends on.