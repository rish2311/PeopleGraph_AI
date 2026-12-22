# Day 3 UI & Campaign Audit (`docs/ui-audit.md`)

## 1. Existing Frontend Routes & API Client
- **Campaign pages (outreach):**
  - `apps/web/src/app/campaigns/page.tsx`: lists user-owned email outreach campaigns (`fetchCampaigns`).
  - `apps/web/src/app/campaigns/new/page.tsx`: create outreach campaign.
  - `apps/web/src/app/campaigns/[id]/page.tsx`: outreach campaign detail & email generation.
  - `apps/web/src/app/campaigns/[id]/edit/page.tsx`: edit outreach campaign.
- **API client:** `apps/web/src/lib/api.ts` (uses `NEXT_PUBLIC_API_URL`, defaults to `http://localhost:8000`).
- **No `packages/contracts/src/api.ts` or `scripts/generate_contracts.py` exists in this repo.** TypeScript types live directly in `apps/web/src/lib/api.ts`.

## 2. Reusable UI Components & Shell
- `apps/web/src/components/AppShell.tsx`: sidebar navigation (`People`, `Leads`, `Campaigns`, `Profile`, `Settings`, `Logout`), topbar, theme toggle, responsive mobile menu.
- `lucide-react` icons and existing global CSS design tokens (`people-table-panel`, `people-table-toolbar`, `people-table-primary-button`, etc. in `apps/web/src/app/globals.css`).

## 3. Existing Models & Endpoints (Decision: No Duplicate Source of Truth)
- `leads` table (`Lead`): saved directory **people** for outreach campaigns.
- `leadgen_campaigns`, `leadgen_campaign_companies`, `campaign_contacts`: Day 1 + Day 2 **lead discovery** source of truth.
- **Decision:** Keep outreach `leads` untouched. The new Day 3 leads view (`GET /api/v1/leadgen/campaigns/{id}/leads`) reads directly as a **query/view over `campaign_contacts` joined with `companies` and `leadgen_campaign_companies`**, adding a single `review_status` column (`new` | `approved` | `rejected`) on `campaign_contacts` (migration `0012_leadgen_day3.py`) rather than creating a parallel table.

## 4. Auth Pattern
- `apps/web/src/lib/auth.ts`: stores signed-in user in `localStorage` (`peoplegraph.auth.user`).
- `authHeaders()` in `apps/web/src/lib/api.ts` sends `X-User-Id: <user.id>` on every request.
- API resolves user via `app.modules.auth.deps.get_current_user`.
- All new Day 3 leadgen endpoints enforce `get_current_user` and verify campaign ownership (`created_by == user.id` when `created_by` is set).

## 5. Progress Strategy (Polling vs SSE)
- No SSE helper exists in the repo.
- **Decision:** Use `GET /api/v1/leadgen/campaigns/{id}/progress` polled every **3 seconds** from the UI while status is active (`queued`, `expanding`, `discovering`, `enriching`, `finding_contacts`).

---

## Reuse / Extend / New Table

| Area | Action | Path | Notes |
|---|---|---|---|
| `AppShell.tsx` | **Extend** | `apps/web/src/components/AppShell.tsx` | Add `Discover` nav link (`/discover`) |
| `apps/web/src/lib/api.ts` | **Extend** | `apps/web/src/lib/api.ts` | Add typed leadgen Day 3 API client functions |
| `campaign_contacts` | **Extend** | `apps/api/app/db/models.py`, `alembic/versions/0012_leadgen_day3.py` | Add `review_status` + `leadgen_campaigns.prompt` |
| `intent.py` | **New** | `apps/api/app/modules/leadgen/intent.py` | Free-text prompt → `CampaignIntent` via Gemini |
| `export.py` | **New** | `apps/api/app/modules/leadgen/export.py` | Injection-safe `openpyxl` XLSX + CSV export |
| Leadgen API routes | **Extend** | `apps/api/app/modules/leadgen/router.py` | Add prompt creation, `/leads`, review PATCH/bulk, `/progress`, `/cancel`, `/export.xlsx` |
| Discover Campaign UI | **New** | `apps/web/src/app/discover/page.tsx` | Prompt box, editable intent chips, live polling progress, filterable leads table, evidence drawer, review actions, XLSX/CSV download, history |
| Runbook & Compose | **New / Extend** | `docs/leadgen-runbook.md`, `compose.yaml` | Operations runbook + optional worker service |
