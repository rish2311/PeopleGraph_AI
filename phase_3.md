PHASE 3 — LIVE DISCOVERY, COMPLETE PRODUCT, GOVERNANCE & DEPLOYMENT

Estimated duration: Weeks 6–8

Primary objective: Extend the AI search system to discover new profiles from permitted sources, complete the product experience, and deliver a tested zero-paid-service MVP.

Phase completion milestone: Users can search existing records, initiate approved discovery for additional companies, receive new results, save searches, and run the entire application locally.

3.1 Implement on-demand discovery

Phase 1 supports ingestion of known sources. Phase 3 extends that capability into an interactive discovery workflow.

Example:

User searches:

"Find engineering managers at ExampleTech."

The system:

Resolves the company.

Searches the existing database.

Returns known results.

Checks the indexed coverage.

Offers an external discovery action.

Starts a bounded job against approved sources when requested.

Extracts and validates newly available records.

Indexes new permitted profiles.

Returns newly discovered results.

Discovery must not promise complete employee coverage.

Do not crawl arbitrary unknown URLs merely because they appear in a user prompt.

3.2 Discovery job architecture

Implement a worker flow containing:

Company resolution.

Approved source selection.

Page discovery.

Content fetching.

Structured extraction.

Validation.

Deduplication.

Database persistence.

Search index updates.

Final job summary.

Enforce:

Domain allowlists.

Per-domain concurrency limits.

Maximum pages per job.

Retry limits.

Job execution deadlines.

Manual cancellation.

Source-specific restrictions.

Duplicate-job prevention.

Resource usage monitoring.

Track discovered, accepted, duplicate, rejected and failed records separately.

3.3 Real-time discovery streaming

Implement Server-Sent Events for discovery progress.

The frontend should display:

Job status.

Pages processed.

Candidate profiles found.

Accepted profiles.

Rejected or duplicate records.

New search results.

Failure messages.

Newly discovered profiles should become searchable as soon as they pass validation and indexing.

APIs

POST /api/v1/discovery/jobs

GET /api/v1/discovery/jobs/{id}

GET /api/v1/discovery/jobs/{id}/events

POST /api/v1/discovery/jobs/{id}/cancel

3.4 Complete the company intelligence module

Every indexed company should have a dedicated page containing:

Company name and domain.

Industry and location.

Publicly supported company description.

Available company-size information.

Indexed employees.

Role and department distributions.

Locations represented in the indexed dataset.

Source references.

Data freshness indicators.

Clearly label employee counts as indexed counts, not total workforce counts.

Avoid generating organizational reporting relationships without actual supporting evidence.

3.5 Implement saved searches and collections

Allow users to:

Save search filter configurations.

Name searches.

Reopen searches.

Update saved filters.

Delete searches.

Create personal collections.

Export permitted records.

Bulk exports should respect source licensing, access controls and usage limits.

3.6 Improve professional profile enrichment

Complete profile pages with:

Current role and company.

Past employment.

Professional summary.

Publicly supported skills.

Education if available and permitted.

Relevant professional links.

Source evidence.

Last-observed timestamps.

Verification and uncertainty indicators.

Do not attempt to infer private emails or phone numbers.

Paid contact enrichment and large-scale contact discovery remain outside the zero-cost MVP.

3.7 Implement governance and correction workflows

Provide a way for individuals to request correction or removal of professional information.

Implement:

Privacy request submission.

Administrative review.

Record correction.

Record removal.

Removal from vector indexes.

Removal from caches.

Suppression to prevent re-ingestion.

Audit logging.

Data retention controls.

Foundational protections must already exist in Phase 1; Phase 3 completes the user-facing workflow and operational testing.

3.8 Strengthen application security

Review:

Authentication and authorization.

SQL injection protections.

SSRF prevention.

Prompt injection defenses.

Source policy enforcement.

CORS configuration.

API request limits.

Export authorization.

Secure session management.

Input validation.

Secrets management.

Upload restrictions.

Safe logging practices.

All scraped website content must be treated as untrusted input.

3.9 Add observability

Track:

Search request counts.

Search latency.

AI inference latency.

Embedding generation time.

LLM structured-output failures.

Ingestion job success rates.

Source failure rates.

Profile verification rates.

Duplicate detection.

Queue length.

Memory and CPU usage.

Use local structured logging and free observability tooling where useful.

3.10 Complete the frontend

The final application should provide:

Landing page.

Authentication.

User dashboard.

Traditional people search.

AI chatbot.

Employee profile pages.

Company directory.

Company intelligence pages.

Live discovery status.

Saved searches.

Account settings.

Privacy/correction requests.

Admin dashboard.

Use consistent loading, empty, error and success states.

Ensure the experience works on desktop and mobile layouts.

3.11 Full end-to-end testing

Test the complete workflow:

Company name → Approved discovery → Extraction → Validation → Deduplication → Persistence → Embeddings → SQL/hybrid retrieval → Chatbot → Source-backed results

Also test:

Failed background jobs.

Interrupted local LLM execution.

Duplicate discovery requests.

Removed profiles being rediscovered.

Empty datasets.

Unavailable source websites.

Conflicting professional information.

Unauthorized access.

Malicious crawled content.

Streaming connection failures.

Database restoration.

Application startup from a clean environment.

3.12 Local deployment

Create a complete Docker Compose development configuration.

Services:

Next.js frontend.

FastAPI backend.

PostgreSQL with pgvector.

Background processing worker.

Optional Redis if introduced.

Locally running Ollama.

Provide a documented process to:

Clone the repository.

Configure environment variables.

Start the database.

Apply migrations.

Download the selected local AI model.

Start the backend and workers.

Start the frontend.

Import permitted seed data.

Run tests.

Execute a sample employee search.

The required deployment target is a complete locally runnable MVP with no paid external services.

An always-on public deployment is optional because permanently free hosting for inference and crawling is not guaranteed.

3.13 Final launch acceptance criteria

The product must pass all of the following:

Employee and company search work correctly.

The chatbot handles natural-language search.

RAG retrieves and cites actual evidence.

Structured conversational filters work across multiple turns.

Semantic and hybrid retrieval operate locally.

On-demand discovery processes approved public sources.

Profiles are validated before publication.

Users can save and revisit searches.

Privacy and correction workflows function.

Restricted or unapproved sources are not accessed.

The application runs without paid API credentials.

Backend and frontend automated tests pass.

Performance and resource usage are measured.

A clean local installation reproduces the working application.

Result: A complete, zero-paid-service, AI-powered people discovery MVP.

Engineering principles across all three phases

1. Every phase must remain functional

Do not begin building a feature that depends on an unfinished previous phase.

Phase 1 must operate without AI.

Phase 2 must operate without external live discovery.

Phase 3 adds live discovery and product completion without replacing the working search and AI systems.

2. Prioritize data quality

Professional information must be source-backed, dated, and verifiable.

Incorrect employee identities, misattributed employment histories and unsupported AI claims are not acceptable shortcuts.

3. Use AI where it improves the system

Use SQL for exact filters and aggregations.

Use embeddings for semantic similarity.

Use the LLM for natural-language understanding and evidence-grounded explanations.

Use multi-step agentic workflows only when simpler deterministic logic is insufficient.

4. Keep infrastructure simple

Begin with:

One FastAPI application.

One PostgreSQL database.

One background worker.

One Next.js frontend.

One local model runtime.

Do not add Kubernetes, Kafka, Neo4j or microservices without a proven technical need.

5. Enforce zero paid dependency

All required workflows must work without:

Paid LLM APIs.

Paid embeddings APIs.

Paid search APIs.

Paid employee enrichment providers.

Paid managed databases.

Paid cloud infrastructure.

Optional free-tier integrations must never become mandatory for the local MVP.

6. Treat data acquisition as the principal risk

The platform's functionality is constrained by the data it can legally and reliably acquire.

It is better to demonstrate accurate search over 200 validated professional records than inaccurate search over thousands of unverified records.

Final definition of done

Phase 1: An independent, source-backed people directory and traditional search engine.

Phase 2: An independent AI intelligence layer with local inference, semantic retrieval, RAG and conversational search.

Phase 3: An integrated people intelligence application with permitted live discovery, completed product modules, security, governance, testing and local deployment.

The MVP is complete when all three phases pass their acceptance gates and the entire system works end-to-end without any paid API dependency.