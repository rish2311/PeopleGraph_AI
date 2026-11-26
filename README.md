# PeopleGraph AI — runnable starter

A **Phase 1 foundation**, not a finished Apollo clone. Includes:
- Next.js App Router frontend with a working people-search UI
- FastAPI modular backend with `/health`, people and company endpoints
- PostgreSQL 17 + pgvector and `pg_trgm`
- SQLAlchemy models and an Alembic migration
- Optional clearly **fictional** demo seed
- Structure for later ingestion, AI, and discovery features

## Requirements

Docker Engine / Docker Desktop / Podman Compose with Compose support and network access for pulling dependencies; approximately 4 GB RAM available for the starter (AI is not running yet).

## Start

```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
curl http://localhost:8000/health
```

Open http://localhost:3000 (web), http://localhost:8000/docs (API docs).

To show one **fictional** test record:

```bash
docker compose exec api python -m app.scripts.seed_demo
```

Refresh the web UI and search `Avery` or `Example Systems`. Do **not** claim the synthetic person is real.

## Tests

```bash
docker compose exec api pytest -q
```

## Stop

```bash
docker compose down
```

`docker compose down -v` also deletes your local database volume — only use when you want to destroy data.

## Roadmap

Phase 1: source allowlist + ingestion jobs + verified data, company and people search, authentication.
Phase 2: Ollama, local embeddings, pgvector/hybrid search, chatbot, citations and filter state.
Phase 3: approved on-demand discovery, SSE, saved searches, privacy workflows and deployable hardening.

## Security and limitations

- Local development defaults only; simple test credentials in `.env.example` MUST be replaced before any public access.
- API and database ports bind to 127.0.0.1 on the host.
- There is **no authentication** in this starter. Do not expose it to public networks.
- Search uses basic `ILIKE`; full-text search and vector search are future phases.
- No real employee source harvesting is implemented until source permissions are validated.
- Dependencies are version-ranged, not lockfile-pinned. Commit generated lockfiles after initial install for reproducibility.
- pgvector is installed at the database level; profile vector schema is a later migration.
