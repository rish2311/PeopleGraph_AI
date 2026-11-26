# Worker modules — staged rollout

Phase 1: implement source allowlist, ingestion job state, safe extraction, normalization, entity resolution, and source provenance here. Do not run unrestricted crawling. The initial Docker Compose deliberately starts no worker because there is no approved collection pipeline yet.

Phase 2: add local embeddings and Ollama-backed query parsing inside the API AI module.

Phase 3: add user-triggered discovery jobs and SSE status updates.
