from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import get_db
from app.modules.auth.deps import get_current_user
from app.modules.leads.schemas import (
    AddLeadRequest,
    AddLeadResponse,
    LeadIdsOut,
    LeadListOut,
    LeadMutationResponse,
    ManualLeadRequest,
    UpdateLeadRequest,
)
from app.modules.leads.service import (
    LeadError,
    add_lead,
    create_manual_lead,
    delete_lead,
    lead_person_ids_for_user,
    list_leads_for_user,
    update_lead,
)

router = APIRouter(prefix="/leads", tags=["leads"])


@router.get("", response_model=LeadListOut)
def list_leads(
    q: str = Query("", max_length=120),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> LeadListOut:
    total, items = list_leads_for_user(db, user, q=q, limit=limit, offset=offset)
    return LeadListOut(total=total, items=items)


@router.get("/person-ids", response_model=LeadIdsOut)
def list_lead_person_ids(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> LeadIdsOut:
    return LeadIdsOut(person_ids=lead_person_ids_for_user(db, user))


@router.post("/manual", response_model=AddLeadResponse, status_code=201)
def create_manual_lead_endpoint(
    payload: ManualLeadRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AddLeadResponse:
    try:
        lead = create_manual_lead(db, user, payload)
    except LeadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return AddLeadResponse(
        lead_id=lead.id,
        person_id=lead.person_id,
        message="Lead created successfully.",
    )


@router.post("", response_model=AddLeadResponse, status_code=201)
def create_lead(
    payload: AddLeadRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AddLeadResponse:
    try:
        lead = add_lead(db, user, payload.person_id)
    except LeadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return AddLeadResponse(
        lead_id=lead.id,
        person_id=lead.person_id,
        message="Person added to your leads.",
    )


@router.patch("/{lead_id}", response_model=LeadMutationResponse)
def patch_lead(
    lead_id: int,
    payload: UpdateLeadRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> LeadMutationResponse:
    try:
        lead, person = update_lead(db, user, lead_id, payload)
    except LeadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return LeadMutationResponse(
        lead_id=lead.id,
        person_id=lead.person_id,
        message="Lead updated successfully.",
        person=person,
    )


@router.delete("/{lead_id}", status_code=204)
def remove_lead(
    lead_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    try:
        delete_lead(db, user, lead_id)
    except LeadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
