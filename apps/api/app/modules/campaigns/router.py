from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import User
from app.db.session import get_db
from app.modules.auth.deps import get_current_user
from app.modules.campaigns.executions import (
    ExecutionError,
    dispatch_execution,
    dispatch_executions_concurrently,
    get_campaign_execution,
    list_campaign_executions,
    queue_campaign_executions,
    queue_member_execution,
)
from app.modules.campaigns.import_discovered import (
    ImportDiscoveredError,
    import_discovered_into_campaign,
)
from app.modules.campaigns.schemas import (
    AddCampaignMemberRequest,
    CampaignCreateRequest,
    CampaignDetailOut,
    CampaignExecutionOut,
    CampaignListOut,
    CampaignMemberOut,
    CampaignMemberResponse,
    CampaignOut,
    CampaignUpdateRequest,
    ExecutionListOut,
    RunCampaignOut,
    SendCampaignEmailsRequest,
    SendCampaignOut,
    SendMemberEmailRequest,
    SendMemberResultOut,
    TriggerExecutionsRequest,
    UpdateMemberEmailRequest,
)
from app.modules.campaigns.send import send_campaign_emails, send_member_email
from app.modules.campaigns.service import (
    CampaignError,
    add_lead_to_campaign,
    create_campaign,
    delete_campaign,
    get_campaign_detail,
    list_campaigns_for_user,
    remove_campaign_member,
    update_campaign,
    update_member_email,
)

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get("", response_model=CampaignListOut)
def list_campaigns(
    q: str = Query("", max_length=120),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignListOut:
    items = list_campaigns_for_user(db, user, q=q)
    return CampaignListOut(total=len(items), items=items)


@router.post("", response_model=CampaignOut, status_code=201)
def create_campaign_endpoint(
    payload: CampaignCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignOut:
    try:
        return create_campaign(db, user, payload)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/{campaign_id}", response_model=CampaignDetailOut)
def get_campaign(
    campaign_id: int,
    q: str = Query("", max_length=120),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignDetailOut:
    try:
        campaign, members = get_campaign_detail(db, user, campaign_id, q=q)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return CampaignDetailOut(campaign=campaign, members=members)


@router.patch("/{campaign_id}", response_model=CampaignOut)
def patch_campaign(
    campaign_id: int,
    payload: CampaignUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignOut:
    try:
        return update_campaign(db, user, campaign_id, payload)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.delete("/{campaign_id}", status_code=204)
def remove_campaign(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    try:
        delete_campaign(db, user, campaign_id)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/{campaign_id}/executions", response_model=ExecutionListOut)
def list_executions(
    campaign_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ExecutionListOut:
    try:
        return list_campaign_executions(db, user, campaign_id)
    except ExecutionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/{campaign_id}/executions/{execution_id}", response_model=CampaignExecutionOut)
def get_execution(
    campaign_id: int,
    execution_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignExecutionOut:
    try:
        return get_campaign_execution(db, user, campaign_id, execution_id)
    except ExecutionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/{campaign_id}/run", response_model=RunCampaignOut)
def run_campaign_endpoint(
    campaign_id: int,
    background_tasks: BackgroundTasks,
    payload: TriggerExecutionsRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> RunCampaignOut:
    try:
        result = queue_campaign_executions(db, user, campaign_id, payload, cfg=settings)
    except ExecutionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if result.execution_ids:
        background_tasks.add_task(dispatch_executions_concurrently, result.execution_ids, cfg=settings)
    return result


@router.post("/{campaign_id}/members", response_model=CampaignMemberResponse, status_code=201)
def add_member(
    campaign_id: int,
    payload: AddCampaignMemberRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignMemberResponse:
    try:
        member = add_lead_to_campaign(db, user, campaign_id, payload.person_id)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return CampaignMemberResponse(
        member_id=member.id,
        campaign_id=member.campaign_id,
        person_id=member.person_id,
        message="Lead added to campaign.",
    )


@router.post(
    "/{campaign_id}/members/{member_id}/generate-email",
    response_model=CampaignExecutionOut,
)
def generate_email_endpoint(
    campaign_id: int,
    member_id: int,
    background_tasks: BackgroundTasks,
    force: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignExecutionOut:
    try:
        execution = queue_member_execution(db, user, campaign_id, member_id, force=force, cfg=settings)
    except ExecutionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if execution.status == "queued":
        background_tasks.add_task(dispatch_execution, execution.id, cfg=settings)
    return execution


@router.patch(
    "/{campaign_id}/members/{member_id}/email",
    response_model=CampaignMemberOut,
)
def patch_member_email(
    campaign_id: int,
    member_id: int,
    payload: UpdateMemberEmailRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignMemberOut:
    try:
        return update_member_email(db, user, campaign_id, member_id, payload)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post(
    "/{campaign_id}/members/{member_id}/send",
    response_model=SendMemberResultOut,
)
def send_member_email_endpoint(
    campaign_id: int,
    member_id: int,
    payload: SendMemberEmailRequest | None = None,
    force: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SendMemberResultOut:
    body = payload or SendMemberEmailRequest()
    try:
        return send_member_email(
            db,
            user,
            campaign_id,
            member_id,
            account_id=body.account_id,
            force=force,
            cfg=settings,
        )
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/{campaign_id}/send", response_model=SendCampaignOut)
def send_campaign_endpoint(
    campaign_id: int,
    payload: SendCampaignEmailsRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SendCampaignOut:
    try:
        return send_campaign_emails(db, user, campaign_id, payload, cfg=settings)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post(
    "/{campaign_id}/executions/{execution_id}/retry",
    response_model=CampaignExecutionOut,
)
def retry_execution(
    campaign_id: int,
    execution_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CampaignExecutionOut:
    try:
        current = get_campaign_execution(db, user, campaign_id, execution_id)
        if current.status != "failed" or not current.retryable:
            raise ExecutionError("Only retryable failed executions can be retried.", status_code=400)
        return queue_member_execution(
            db,
            user,
            campaign_id,
            current.member_id,
            force=True,
            cfg=settings,
        )
    except ExecutionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.delete("/{campaign_id}/members/{member_id}", status_code=204)
def delete_member(
    campaign_id: int,
    member_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    try:
        remove_campaign_member(db, user, campaign_id, member_id)
    except CampaignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


class ImportDiscoveredRequest(BaseModel):
    discovery_campaign_id: int
    lead_ids: list[int] | None = Field(default=None, max_length=1000)
    only_approved: bool = False
    require_email: bool = True


class ImportDiscoveredOut(BaseModel):
    imported: int
    skipped_no_email: int
    skipped_duplicate: int
    skipped_suppressed: int


@router.post("/{campaign_id}/import-discovered", response_model=ImportDiscoveredOut)
def import_discovered_endpoint(
    campaign_id: int,
    payload: ImportDiscoveredRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ImportDiscoveredOut:
    try:
        result = import_discovered_into_campaign(
            db,
            user,
            outreach_campaign_id=campaign_id,
            discovery_campaign_id=payload.discovery_campaign_id,
            lead_ids=payload.lead_ids,
            only_approved=payload.only_approved,
            require_email=payload.require_email,
        )
    except ImportDiscoveredError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return ImportDiscoveredOut(**result)
