# How to run PeopleGraph AI

Two ways to run the app:

1. **Everything in Docker** — database, API, and web UI.
2. **App on your machine, database in Docker** — Postgres stays in Compose; FastAPI and Next.js run locally.

Local development defaults only. There is no authentication. Do not expose these ports on a public network.

## What you need

| Mode | Tools |
| --- | --- |
| Everything in Docker | Docker Desktop (or another engine with Compose). About 4 GB RAM. |
| App on the host, database in Docker | Docker, Python 3.12, Node.js 22. |

Copy the example env file once, from the repo root:

```bash
cp .env.example .env
```

The checked-in defaults are for local development. Replace `POSTGRES_PASSWORD` and any API keys before anything leaves your machine.

Ports:

| Service | URL |
| --- | --- |
| Web UI | http://localhost:3000 |
| API | http://localhost:8000 |
| API docs | http://localhost:8000/docs |
| Health | http://localhost:8000/health |
| Postgres | `127.0.0.1:5432` |

---

## 1. Everything in Docker

From the repo root:

```bash
docker compose up --build -d
docker compose ps
curl http://localhost:8000/health
```

Open http://localhost:3000 and http://localhost:8000/docs.

`compose.yaml` starts three services:

- `db` — PostgreSQL 17 with pgvector (`pgvector/pgvector:0.8.7-pg17-trixie`)
- `api` — runs `alembic upgrade head`, then Uvicorn with reload
- `web` — `npm run dev`

Inside Compose, `DATABASE_URL` uses the hostname `db` (the database service name). That hostname only works between containers.

Optional fictional demo row:

```bash
docker compose exec api python -m app.scripts.seed_demo
```

Refresh the UI and search `Avery` or `Example Systems`. That person is synthetic.

Tests:

```bash
docker compose exec api pytest -q
```

Stop the stack. This keeps the database volume:

```bash
docker compose down
```

`docker compose down -v` also deletes the Postgres volume.

Logs:

```bash
docker compose logs -f api
docker compose logs -f web
docker compose logs -f db
```

---

## 2. App on your machine, database in Docker

Start only Postgres:

```bash
docker compose up -d db
docker compose ps
```

Wait until `db` is healthy. It listens on `127.0.0.1:5432` with the user, password, and database from `.env` (`peoplegraph` / `peoplegraph_dev_only` / `peoplegraph` if you kept the example values).

### API

The API reads environment variables and a `.env` file in the **current working directory**. The repo-root `.env` sets `DATABASE_URL` to `...@db:5432/...`, which is correct for Compose and wrong for a process on your Mac. Do not export that URL for the local API.

Run the API from `apps/api` without loading the root `.env`. The app defaults already point at Postgres on localhost:

`postgresql+psycopg://peoplegraph:peoplegraph_dev_only@localhost:5432/peoplegraph`

```bash
cd apps/api
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If your Postgres user or password is different from the defaults, set `DATABASE_URL` before Alembic and Uvicorn. The host must be `localhost` or `127.0.0.1`, not `db`:

```bash
export DATABASE_URL=postgresql+psycopg://peoplegraph:peoplegraph_dev_only@127.0.0.1:5432/peoplegraph
```

Check it:

```bash
curl http://localhost:8000/health
```

Optional demo seed (same venv, from `apps/api`):

```bash
python -m app.scripts.seed_demo
```

Tests (same venv, from `apps/api`):

```bash
pytest -q
```

### Web

In a second terminal, from the repo root:

```bash
cd apps/web
npm install
npm run dev
```

The UI calls `NEXT_PUBLIC_API_URL`, which defaults to `http://localhost:8000`. To point it somewhere else, add `apps/web/.env.local`:

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Restart `npm run dev` after changing that file. Next.js only reads env files inside `apps/web`, not the repo-root `.env`.

Open http://localhost:3000.

### Stop

Stop the API and the Next.js process with Ctrl+C. Stop the database and keep its data:

```bash
docker compose stop db
```

Remove the database container and delete its data:

```bash
docker compose down -v
```

---

## Chat provider (optional)

Search works without a chat model. Chat uses `CHAT_PROVIDER` in the environment.

| Provider | What to set when the API runs in Docker | What to set when the API runs on the host |
| --- | --- | --- |
| `ollama` (default) | `OLLAMA_BASE_URL=http://host.docker.internal:11434` (already in `.env.example`). Ollama itself runs on the host. | `OLLAMA_BASE_URL=http://localhost:11434` (the API default if you do not load the root `.env`). |
| `gemini` | `CHAT_PROVIDER=gemini`, `GEMINI_MODEL`, and `GEMINI_API_KEY` in the repo-root `.env`. Compose passes them into the API container. | Export the same three variables in the terminal where you start Uvicorn. |

When Gemini is selected and a question matches nobody in the local index, chat calls Crustdata `POST /person/search` before Gemini Google Search. Put `CRUSTDATA_API_KEY` or `CRUST_DATA_API_KEY` in the repo-root `.env`. Compose passes that variable into the API container. A Uvicorn process started from `apps/api` reads only those two names from the root `.env`, so the Compose `DATABASE_URL` is left alone. An empty key skips the call. Crustdata profiles are not written into the local database.

Pull a local model before using Ollama, for example:

```bash
ollama pull llama3.2:3b
```

---

## Which `DATABASE_URL` to use

| Where the API runs | Host in `DATABASE_URL` |
| --- | --- |
| Inside Compose (`docker compose up`) | `db` |
| On your machine, with `docker compose up -d db` | `localhost` or `127.0.0.1` |

Example for the host:

```text
postgresql+psycopg://peoplegraph:peoplegraph_dev_only@127.0.0.1:5432/peoplegraph
```
