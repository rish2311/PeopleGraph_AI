"""FastAPI router for leadgen discovery, contacts, leads view, and exports (Days 1–3)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from sqlalchemy.orm import Session

from app.db.models import LeadgenCampaign, User
from app.db.session import get_db
from app.modules.auth.deps import get_current_user
from app.modules.leadgen.intent import parse_campaign_prompt
from app.modules.leadgen.queue import queue_stats
from app.modules.leadgen.schemas import (
    BulkLeadReviewOut,
    BulkLeadReviewRequest,
    CampaignContactListOut,
    CampaignHistoryOut,
    CampaignProgressOut,
    ContactRunRequestOut,
    ContactStatsOut,
    LeadListOut,
    LeadReviewUpdate,
    LeadSummaryOut,
    LeadgenCampaignCreate,
    LeadgenCampaignOut,
    LeadgenCompanyListOut,
    QueueStatsOut,
)
from app.modules.leadgen.service import (
    bulk_update_lead_review,
    cancel_campaign,
    count_active_campaigns_for_user,
    create_leadgen_campaign,
    enqueue_contact_find_for_campaign,
    export_campaign_csv,
    export_contacts_csv,
    export_filtered_leads_csv,
    export_filtered_leads_xlsx,
    get_campaign_progress,
    get_contact_stats,
    get_leadgen_campaign,
    get_leads_summary,
    list_campaign_companies,
    list_campaign_contacts,
    list_campaigns_for_user,
    list_leads,
    update_lead_review,
)

router = APIRouter(prefix="/leadgen", tags=["leadgen"])

MAX_CONCURRENT_CAMPAIGNS_PER_USER = 2


def _campaign_out(campaign: LeadgenCampaign, *, assumed_role_note: str | None = None) -> LeadgenCampaignOut:
    return LeadgenCampaignOut(
        id=campaign.id,
        industry=campaign.industry,
        location=campaign.location,
        role=campaign.role,
        prompt=campaign.prompt,
        status=campaign.status,
        config=campaign.config,
        summary=campaign.summary,
        assumed_role_note=assumed_role_note,
        created_at=campaign.created_at,
        finished_at=campaign.finished_at,
    )


def _require_owned_campaign(db: Session, campaign_id: int, user: User) -> LeadgenCampaign:
    campaign = get_leadgen_campaign(db, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Leadgen campaign not found.")
    if campaign.created_by is not None and campaign.created_by != user.id:
        raise HTTPException(status_code=403, detail="You do not have access to this campaign.")
    return campaign


@router.get("/campaigns", response_model=CampaignHistoryOut)
def list_campaigns_endpoint(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignHistoryOut:
    items = list_campaigns_for_user(db, user)
    return CampaignHistoryOut(items=[_campaign_out(c) for c in items])


@router.post("/campaigns", response_model=LeadgenCampaignOut, status_code=201)
async def create_campaign_endpoint(
    payload: LeadgenCampaignCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if count_active_campaigns_for_user(db, user.id) >= MAX_CONCURRENT_CAMPAIGNS_PER_USER:
        raise HTTPException(
            status_code=429,
            detail=f"You already have {MAX_CONCURRENT_CAMPAIGNS_PER_USER} running campaigns. Wait for one to finish or cancel it.",
        )

    assumed_note: str | None = None
    if payload.prompt and not (payload.industry and payload.location):
        intent, assumed_note = await parse_campaign_prompt(payload.prompt, db=db)
        if intent.clarification_needed:
            return JSONResponse(status_code=422, content={"clarification": intent.clarification_needed})
        payload = payload.model_copy(
            update={
                "industry": intent.industry,
                "location": intent.location,
                "role": intent.role or "",
                "max_companies": intent.target_count or payload.max_companies,
            }
        )
    elif not (payload.industry and payload.location):
        return JSONResponse(
            status_code=422,
            content={"clarification": "Please provide a prompt or both industry and location."},
        )

    campaign = create_leadgen_campaign(db, user, payload, enqueue_job=True)
    return _campaign_out(campaign, assumed_role_note=assumed_note)


@router.get("/campaigns/{campaign_id}", response_model=LeadgenCampaignOut)
def get_campaign_endpoint(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> LeadgenCampaignOut:
    campaign = _require_owned_campaign(db, campaign_id, user)
    return _campaign_out(campaign)


@router.get("/campaigns/{campaign_id}/progress", response_model=CampaignProgressOut)
def get_progress_endpoint(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignProgressOut:
    campaign = _require_owned_campaign(db, campaign_id, user)
    return get_campaign_progress(db, campaign)


@router.post("/campaigns/{campaign_id}/cancel", response_model=LeadgenCampaignOut)
def cancel_campaign_endpoint(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> LeadgenCampaignOut:
    campaign = _require_owned_campaign(db, campaign_id, user)
    updated = cancel_campaign(db, campaign)
    return _campaign_out(updated)


@router.get("/campaigns/{campaign_id}/companies", response_model=LeadgenCompanyListOut)
def list_companies_endpoint(
    campaign_id: int,
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> LeadgenCompanyListOut:
    _require_owned_campaign(db, campaign_id, user)
    total, items = list_campaign_companies(db, campaign_id, status=status, limit=limit, offset=offset)
    return LeadgenCompanyListOut(total=total, items=items, limit=limit, offset=offset)


@router.get("/campaigns/{campaign_id}/leads", response_model=LeadListOut)
def list_leads_endpoint(
    campaign_id: int,
    status: str | None = Query(default=None),
    contact_type: str | None = Query(default=None),
    min_confidence: float | None = Query(default=None, ge=0.0, le=1.0),
    has_email: bool | None = Query(default=None),
    has_phone: bool | None = Query(default=None),
    q: str = Query(default="", max_length=120),
    sort: str = Query(default="confidence"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> LeadListOut:
    _require_owned_campaign(db, campaign_id, user)
    total, items = list_leads(
        db,
        campaign_id,
        review_status=status,
        contact_type=contact_type,
        min_confidence=min_confidence,
        has_email=has_email,
        has_phone=has_phone,
        q=q,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return LeadListOut(total=total, items=items, limit=limit, offset=offset)


@router.get("/campaigns/{campaign_id}/leads/summary", response_model=LeadSummaryOut)
def leads_summary_endpoint(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> LeadSummaryOut:
    _require_owned_campaign(db, campaign_id, user)
    return get_leads_summary(db, campaign_id)


@router.patch("/campaigns/{campaign_id}/leads/{lead_id}")
def review_lead_endpoint(
    campaign_id: int,
    lead_id: int,
    payload: LeadReviewUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, object]:
    _require_owned_campaign(db, campaign_id, user)
    updated = update_lead_review(db, campaign_id, lead_id, payload.review_status)
    if updated is None:
        raise HTTPException(status_code=404, detail="Lead not found.")
    return {"id": updated.id, "review_status": updated.review_status}


@router.post("/campaigns/{campaign_id}/leads/review", response_model=BulkLeadReviewOut)
def bulk_review_leads_endpoint(
    campaign_id: int,
    payload: BulkLeadReviewRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> BulkLeadReviewOut:
    _require_owned_campaign(db, campaign_id, user)
    count = bulk_update_lead_review(db, campaign_id, payload.lead_ids, payload.review_status)
    return BulkLeadReviewOut(updated=count)


@router.get("/campaigns/{campaign_id}/export.xlsx")
def export_xlsx_endpoint(
    campaign_id: int,
    status: str | None = Query(default=None),
    contact_type: str | None = Query(default=None),
    min_confidence: float | None = Query(default=None, ge=0.0, le=1.0),
    has_email: bool | None = Query(default=None),
    has_phone: bool | None = Query(default=None),
    q: str = Query(default="", max_length=120),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    campaign = _require_owned_campaign(db, campaign_id, user)
    data = export_filtered_leads_xlsx(
        db,
        campaign,
        review_status=status,
        contact_type=contact_type,
        min_confidence=min_confidence,
        has_email=has_email,
        has_phone=has_phone,
        q=q,
    )
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="leadgen_campaign_{campaign_id}.xlsx"'},
    )


@router.get("/campaigns/{campaign_id}/export.csv", response_class=PlainTextResponse)
def export_csv_endpoint(
    campaign_id: int,
    status: str | None = Query(default=None),
    contact_type: str | None = Query(default=None),
    min_confidence: float | None = Query(default=None, ge=0.0, le=1.0),
    has_email: bool | None = Query(default=None),
    has_phone: bool | None = Query(default=None),
    q: str = Query(default="", max_length=120),
    mode: str = Query(default="leads"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlainTextResponse:
    campaign = _require_owned_campaign(db, campaign_id, user)
    if mode == "companies":
        csv_text = export_campaign_csv(db, campaign_id, status=status)
    else:
        csv_text = export_filtered_leads_csv(
            db,
            campaign,
            review_status=status,
            contact_type=contact_type,
            min_confidence=min_confidence,
            has_email=has_email,
            has_phone=has_phone,
            q=q,
        )
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="leadgen_campaign_{campaign_id}.csv"'},
    )


@router.get("/queue/stats", response_model=QueueStatsOut)
def queue_stats_endpoint(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> QueueStatsOut:
    stats = queue_stats(db)
    return QueueStatsOut(totals=stats["totals"], by_type=stats["by_type"])


# --- Day 2 Contact Discovery Endpoints ---


@router.post("/campaigns/{campaign_id}/contacts/run", response_model=ContactRunRequestOut)
def run_contacts_endpoint(
    campaign_id: int,
    company_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContactRunRequestOut:
    _require_owned_campaign(db, campaign_id, user)
    enqueued = enqueue_contact_find_for_campaign(db, campaign_id, company_id=company_id)
    return ContactRunRequestOut(campaign_id=campaign_id, enqueued=enqueued)


@router.get("/campaigns/{campaign_id}/contacts", response_model=CampaignContactListOut)
def list_contacts_endpoint(
    campaign_id: int,
    company_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    contact_type: str | None = Query(default=None),
    min_confidence: float | None = Query(default=None, ge=0.0, le=1.0),
    contacts_ready_for_review: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignContactListOut:
    _require_owned_campaign(db, campaign_id, user)
    total, items = list_campaign_contacts(
        db,
        campaign_id,
        company_id=company_id,
        status=status,
        contact_type=contact_type,
        min_confidence=min_confidence,
        contacts_ready_for_review=contacts_ready_for_review,
    )
    return CampaignContactListOut(total=total, items=items)


@router.get("/campaigns/{campaign_id}/contacts/stats", response_model=ContactStatsOut)
def contact_stats_endpoint(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContactStatsOut:
    _require_owned_campaign(db, campaign_id, user)
    return get_contact_stats(db, campaign_id)


@router.get("/campaigns/{campaign_id}/contacts/export.csv", response_class=PlainTextResponse)
def export_contacts_csv_endpoint(
    campaign_id: int,
    contacts_ready_for_review: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlainTextResponse:
    _require_owned_campaign(db, campaign_id, user)
    csv_text = export_contacts_csv(
        db, campaign_id, contacts_ready_for_review=contacts_ready_for_review
    )
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="leadgen_contacts_{campaign_id}.csv"'},
    )
