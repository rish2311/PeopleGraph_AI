# CRM ↔ n8n Campaign Outreach Integration

This document describes the FastAPI CRM backend integration for AI outreach generation via n8n.

> **Note:** This repository is a **FastAPI** monolith (`apps/api`), not NestJS. Endpoints follow the existing `/api/v1` conventions and `X-User-Id` user auth for CRM callers.

## Environment variables

Set these in `apps/api/.env`:

| Variable | Required | Purpose |
|----------|----------|---------|
| `N8N_WEBHOOK_URL` | Yes (to dispatch) | n8n webhook that accepts outreach jobs |
| `N8N_WEBHOOK_SECRET` | Recommended | Bearer token sent to n8n on dispatch |
| `N8N_CALLBACK_SECRET` | Yes (for callbacks) | Shared secret n8n must present on callbacks |
| `N8N_PUBLIC_API_BASE_URL` | Yes | Public CRM base URL embedded as `callback_url` |
| `N8N_HTTP_TIMEOUT_SECONDS` | No (default `20`) | Dispatch HTTP timeout |
| `N8N_DISPATCH_MAX_ATTEMPTS` | No (default `3`) | Retry count for transient dispatch failures |
| `N8N_BULK_CONCURRENCY` | No (default `3`) | Max concurrent n8n dispatches for bulk runs |

Secrets are never returned to the frontend.

## Campaign configuration

Campaigns store outreach instructions as typed columns (validated in Pydantic schemas), plus:

- `config_version` — increments when configuration fields change
- Execution rows store an immutable `config_snapshot` at queue time

New fields include product/service context, value proposition, research instructions, restrictions, and `research_config` JSON.

## CRM → n8n trigger APIs

Authenticated with `X-User-Id` (existing CRM session header).

### Individual lead

`POST /api/v1/campaigns/{campaign_id}/members/{member_id}/generate-email?force=false`

- Validates ownership and membership
- Creates `campaign_executions` row (`queued`) with config snapshot
- Dispatches immediately to n8n
- Returns execution (`dispatched` or `failed`) — **not** the final email body
- Final draft arrives via callback
- If the campaign has no custom `system_prompt`, FastAPI sends `N8N_DEFAULT_SYSTEM_PROMPT`

### Bulk campaign

`POST /api/v1/campaigns/{campaign_id}/run`

Body (optional):

```json
{
  "member_ids": [12, 15],
  "force": false
}
```

- Queues one execution per eligible member
- Returns immediately with `execution_ids`
- Dispatches to n8n in a FastAPI `BackgroundTasks` worker pool (`N8N_BULK_CONCURRENCY`)
- Does **not** wait for email generation

### Visibility

- `GET /api/v1/campaigns/{campaign_id}/executions`
- `GET /api/v1/campaigns/{campaign_id}/executions/{execution_id}`
- `POST /api/v1/campaigns/{campaign_id}/executions/{execution_id}/retry` (retryable failures only)

## Example dispatch payload (CRM → n8n)

All campaign prompt/settings come from the execution `config_snapshot` (not the live campaign row).

```json
{
  "execution": {
    "execution_id": "8f0c2e6a-....",
    "campaign_id": 3,
    "member_id": 12,
    "lead_id": 44,
    "person_id": 44,
    "user_id": 1,
    "workspace_id": 1,
    "config_version": 2,
    "mode": "draft",
    "callback_url": "http://localhost:8000/api/v1/webhooks/n8n/campaign-executions",
    "idempotency_key": "3:12:2:8f0c2e6a-...."
  },
  "system_prompt": "Campaign-specific system prompt (or platform default)",
  "campaign_config": {
    "config_version": 2,
    "name": "SaaS Operations Outreach",
    "description": "...",
    "objective": "book_demo",
    "system_prompt": "...",
    "tone_style": "professional",
    "tone": "professional",
    "personalization_instructions": "...",
    "research_instructions": "...",
    "restrictions": "...",
    "research_config": {},
    "email_length": "medium",
    "call_to_action": "Book a demo",
    "email_sending_mode": "require_approval"
  },
  "campaign": { "...same frozen snapshot..." },
  "lead": {
    "lead_id": 44,
    "person_id": 44,
    "full_name": "Avery Demo",
    "email": "avery@example.test",
    "job_title": "Backend Engineer",
    "company": "Example Systems",
    "website": "https://example.test",
    "industry": "Software",
    "location": "Bengaluru"
  },
  "sender": {
    "user_id": 1,
    "full_name": "Owner User",
    "email": "owner@example.com"
  },
  "settings": {
    "generate_draft_only": true,
    "auto_send": false,
    "email_sending_mode": "require_approval",
    "system_prompt_source": "campaign"
  }
}
```

### Required n8n workflow mapping (manual)

This repository does **not** contain the n8n workflow JSON. After deploying the FastAPI change, update the n8n workflow so the LLM **system message** uses:

- `{{$json.system_prompt}}` (preferred), or
- `{{$json.campaign_config.system_prompt}}` only after applying the same fallback yourself

Keep lead/research fields in the **user** message only. Do not concatenate untrusted research into the system role.

## n8n → CRM callback

`POST /api/v1/webhooks/n8n/campaign-executions`

Auth (any one):

- `Authorization: Bearer <N8N_CALLBACK_SECRET>`
- `X-Webhook-Secret: <N8N_CALLBACK_SECRET>`
- `X-Callback-Secret: <N8N_CALLBACK_SECRET>`
- `X-N8N-Signature: <N8N_CALLBACK_SECRET>`

### Success example

```json
{
  "execution_id": "8f0c2e6a-....",
  "campaign_id": 3,
  "member_id": 12,
  "lead_id": 44,
  "status": "draft_generated",
  "email_subject": "Quick idea for your ops stack",
  "email_body": "Hi Avery, ...",
  "personalization_rationale": "Referenced current role and company domain.",
  "research_summary": "Example Systems focuses on SaaS tooling.",
  "research_sources": [{"title": "Homepage", "url": "https://example.test"}],
  "completed_at": "2026-05-01T12:00:00Z",
  "n8n_execution_ref": "n8n-run-123"
}
```

### Failure example

```json
{
  "execution_id": "8f0c2e6a-....",
  "campaign_id": 3,
  "member_id": 12,
  "lead_id": 44,
  "status": "failed",
  "error_code": "research_timeout",
  "error_message": "Company research timed out",
  "retryable": true,
  "completed_at": "2026-05-01T12:00:00Z"
}
```

Callbacks are idempotent for repeated success/failure of the same terminal state. Successful drafts update both `campaign_executions` and `campaign_members.email_*`.

## Execution lifecycle

`queued` → `dispatched` → (`researching` | `generating`) → `draft_generated`

Failure: `failed`

Dispatch acceptance is **not** treated as generation success. Draft content is only persisted after a successful callback.

## Implementation decisions / assumptions

1. **Stack:** Implemented in FastAPI modules, not NestJS (none exists in this repo).
2. **Tenant model:** There is no separate workspace table; campaign ownership is `campaigns.user_id`. That user id is sent as `workspace_id` for correlation.
3. **Lead identity:** Campaign members point at `people` via `campaign_members`; payload `lead_id` uses `person_id` (CRM “lead” association is user-scoped).
4. **Background jobs:** No Celery/Redis yet. Bulk dispatch uses FastAPI `BackgroundTasks` + a bounded thread pool.
5. **Existing generate/run routes** were reused so the current CRM UI keeps working; behavior now queues n8n jobs instead of calling the local LLM inline.
6. **Sending:** n8n generation remains draft-only (`generate_draft_only: true`, `auto_send: false`). Users edit drafts in the CRM and send from a connected Gmail/Outlook mailbox via OAuth (`PATCH .../members/{id}/email`, `POST .../members/{id}/send`, `POST .../send`).
7. **Auth for n8n:** Shared secrets via env. CRM user auth remains `X-User-Id` for triggers (existing convention).
