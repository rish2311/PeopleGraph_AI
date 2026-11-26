# Architecture decisions

- Modular monolith: Next.js web + FastAPI API + PostgreSQL pgvector.
- Data before AI: Phase 1 search has no LLM dependency.
- Source provenance is mandatory for real professional records.
- Only explicitly approved sources and authorized imports may be indexed.
- Synthetic sample records are never valid evidence about actual people.
- Background worker, AI chat, and auth modules are intentionally not implemented in the starter.
- The HTTP API is a development skeleton, not a secured production API.
