# Leadgen Operations Runbook (`docs/leadgen-runbook.md`)

## 1. Start Services & Migrations
```bash
# API
cd apps/api
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Web UI (new terminal)
cd apps/web
npm run dev
# Open http://localhost:3000/discover
```

## 2. Run & Scale Background Workers
The queue uses PostgreSQL `FOR UPDATE SKIP LOCKED` with lease expiration, so multiple workers are safe to run concurrently:
```bash
# Run 3 concurrent worker processes (from repo root)
python3 scripts/leadgen_worker.py &
python3 scripts/leadgen_worker.py &
python3 scripts/leadgen_worker.py &
```
Check queue health:
```bash
curl -H "X-User-Id: 1" http://localhost:8000/api/v1/leadgen/queue/stats
```

## 3. Rerun / Resume a Campaign
```bash
# Export already-classified companies immediately
python3 scripts/leadgen_run.py --resume-campaign-id 4 --export-only --export mfg_blr.csv

# Retry remaining pending companies with 8 concurrent workers
python3 scripts/leadgen_run.py --resume-campaign-id 4 --concurrency 8 --export mfg_blr.csv
```

## 4. Re-queue Failed Jobs or Clear Fetch Cache
```sql
-- Inspect failed jobs
SELECT id, job_type, campaign_id, attempts, last_error
FROM leadgen_jobs WHERE status = 'failed' ORDER BY updated_at DESC LIMIT 50;

-- Retry failed jobs for a campaign
UPDATE leadgen_jobs
SET status = 'pending', attempts = 0, run_after = NOW(), locked_by = NULL, lease_expires_at = NULL
WHERE campaign_id = 4 AND status = 'failed';

-- Clear expired fetch_cache rows (> 14 days old)
DELETE FROM fetch_cache WHERE fetched_at < NOW() - INTERVAL '14 days';
```

## 5. Governance / Privacy Suppression
Insert into `suppression_entries` (`kind`: `domain`, `email`, `phone`, `company_name`, `person_name`). Suppressed entries are dropped **before storage** (Day 2 `contact_find`) and **excluded from every API list and XLSX/CSV export**.

## 6. Key Environment Variables (`apps/api/.env`)
- `GEMINI_API_KEY`, `LEADGEN_LLM_MODEL_CHEAP=gemini-3.8-flash`, `LEADGEN_LLM_MODEL_SMART=gemini-3.8-flash`
- `GOOGLE_PLACES_API_KEY`, `SERPER_API_KEY`
- `LEADGEN_MAX_SEEDS`, `LEADGEN_MAX_COMPANIES`, `LEADGEN_MAX_LLM_TOKENS`, `LEADGEN_MAX_API_CALLS`
- `LEADGEN_MAX_CONTACT_API_CALLS`, `LEADGEN_MAX_CONTACT_TOKENS`
- `LEADGEN_FETCH_CONCURRENCY`, `LEADGEN_LLM_CONCURRENCY`
