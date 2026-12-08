from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.models import Campaign, CampaignExecution, CampaignMember, Employment, Lead, Person, User
from app.modules.campaigns.schemas import (
    CampaignCreateRequest,
    CampaignMemberOut,
    CampaignOut,
    CampaignUpdateRequest,
    UpdateMemberEmailRequest,
)


class CampaignError(Exception):
    def __init__(self, message: str, *, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _campaign_out(campaign: Campaign, member_count: int | None = None) -> CampaignOut:
    count = member_count if member_count is not None else len(campaign.members)
    return CampaignOut(
        id=campaign.id,
        name=campaign.name,
        description=campaign.description,
        objective=campaign.objective,
        target_audience=campaign.target_audience,
        product_service_context=campaign.product_service_context,
        value_proposition=campaign.value_proposition,
        system_prompt=campaign.system_prompt,
        tone_style=campaign.tone_style,
        personalization_instructions=campaign.personalization_instructions,
        research_instructions=campaign.research_instructions,
        restrictions=campaign.restrictions,
        research_config=campaign.research_config,
        email_length=campaign.email_length,
        call_to_action=campaign.call_to_action,
        email_sending_mode=campaign.email_sending_mode,
        config_version=campaign.config_version or 1,
        status=campaign.status,
        member_count=count,
        created_at=campaign.created_at,
    )


def _member_out(member: CampaignMember) -> CampaignMemberOut:
    person = member.person
    current = next((j.company.name for j in person.jobs if j.status == "current"), None)
    return CampaignMemberOut(
        id=person.id,
        full_name=person.full_name,
        headline=person.headline,
        location=person.location,
        email=person.email,
        phone=person.phone,
        current_company=current,
        source_count=len(person.sources),
        member_id=member.id,
        email_subject=member.email_subject,
        email_body=member.email_body,
        email_status=member.email_status or "pending",
        email_generated_at=member.email_generated_at,
        email_sent_at=member.email_sent_at,
        email_send_error=member.email_send_error,
        latest_execution_id=member.latest_execution_id,
    )


def list_campaigns_for_user(db: Session, user: User, *, q: str = "") -> list[CampaignOut]:
    filters = [Campaign.user_id == user.id]
    if q.strip():
        term = f"%{q.strip()}%"
        filters.append(
            or_(
                Campaign.name.ilike(term),
                Campaign.description.ilike(term),
                Campaign.target_audience.ilike(term),
            )
        )

    campaigns = db.scalars(
        select(Campaign).where(*filters).order_by(Campaign.created_at.desc(), Campaign.id.desc())
    ).all()
    if not campaigns:
        return []

    counts = dict(
        db.execute(
            select(CampaignMember.campaign_id, func.count(CampaignMember.id))
            .where(CampaignMember.campaign_id.in_([c.id for c in campaigns]))
            .group_by(CampaignMember.campaign_id)
        ).all()
    )
    return [_campaign_out(campaign, counts.get(campaign.id, 0)) for campaign in campaigns]


def create_campaign(db: Session, user: User, payload: CampaignCreateRequest) -> CampaignOut:
    if not payload.name:
        raise CampaignError("Campaign name is required.")
    campaign = Campaign(
        user_id=user.id,
        name=payload.name,
        description=payload.description,
        objective=payload.objective,
        target_audience=payload.target_audience,
        product_service_context=payload.product_service_context,
        value_proposition=payload.value_proposition,
        system_prompt=payload.system_prompt,
        tone_style=payload.tone_style,
        personalization_instructions=payload.personalization_instructions,
        research_instructions=payload.research_instructions,
        restrictions=payload.restrictions,
        research_config=payload.research_config,
        email_length=payload.email_length,
        call_to_action=payload.call_to_action,
        email_sending_mode=payload.email_sending_mode,
        config_version=1,
        status=payload.status,
    )
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return _campaign_out(campaign, 0)


def _get_owned_campaign(db: Session, user: User, campaign_id: int) -> Campaign:
    campaign = db.scalar(select(Campaign).where(Campaign.id == campaign_id, Campaign.user_id == user.id))
    if campaign is None:
        raise CampaignError("Campaign not found.", status_code=404)
    return campaign


def _member_query(campaign_id: int):
    return (
        select(CampaignMember)
        .join(Person, Person.id == CampaignMember.person_id)
        .where(CampaignMember.campaign_id == campaign_id)
        .options(
            selectinload(CampaignMember.person).selectinload(Person.jobs).selectinload(Employment.company),
            selectinload(CampaignMember.person).selectinload(Person.sources),
        )
        .order_by(Person.full_name, Person.id)
    )


def get_campaign_detail(
    db: Session, user: User, campaign_id: int, *, q: str = ""
) -> tuple[CampaignOut, list[CampaignMemberOut]]:
    campaign = _get_owned_campaign(db, user, campaign_id)

    filters = [CampaignMember.campaign_id == campaign.id]
    if q.strip():
        term = f"%{q.strip()}%"
        filters.append(
            or_(
                Person.full_name.ilike(term),
                Person.headline.ilike(term),
                Person.location.ilike(term),
                Person.email.ilike(term),
            )
        )

    members = db.scalars(
        select(CampaignMember)
        .join(Person, Person.id == CampaignMember.person_id)
        .where(*filters)
        .options(
            selectinload(CampaignMember.person).selectinload(Person.jobs).selectinload(Employment.company),
            selectinload(CampaignMember.person).selectinload(Person.sources),
        )
        .order_by(Person.full_name, Person.id)
    ).unique().all()

    return _campaign_out(campaign, len(members)), [_member_out(m) for m in members]


CONFIG_FIELDS = {
    "name",
    "description",
    "objective",
    "target_audience",
    "product_service_context",
    "value_proposition",
    "system_prompt",
    "tone_style",
    "personalization_instructions",
    "research_instructions",
    "restrictions",
    "research_config",
    "email_length",
    "call_to_action",
    "email_sending_mode",
}


def update_campaign(db: Session, user: User, campaign_id: int, payload: CampaignUpdateRequest) -> CampaignOut:
    campaign = _get_owned_campaign(db, user, campaign_id)
    data = payload.model_dump(exclude_unset=True)
    config_changed = any(key in CONFIG_FIELDS for key in data)
    for key, value in data.items():
        setattr(campaign, key, value)
    if config_changed:
        campaign.config_version = (campaign.config_version or 1) + 1
    db.commit()
    db.refresh(campaign)
    count = db.scalar(
        select(func.count(CampaignMember.id)).where(CampaignMember.campaign_id == campaign.id)
    ) or 0
    return _campaign_out(campaign, count)


def delete_campaign(db: Session, user: User, campaign_id: int) -> None:
    campaign = _get_owned_campaign(db, user, campaign_id)
    db.delete(campaign)
    db.commit()


def add_lead_to_campaign(db: Session, user: User, campaign_id: int, person_id: int) -> CampaignMember:
    campaign = _get_owned_campaign(db, user, campaign_id)

    lead = db.scalar(select(Lead).where(Lead.user_id == user.id, Lead.person_id == person_id))
    if lead is None:
        raise CampaignError("Only people from your leads can be added to a campaign.", status_code=400)

    existing = db.scalar(
        select(CampaignMember).where(
            CampaignMember.campaign_id == campaign.id,
            CampaignMember.person_id == person_id,
        )
    )
    if existing is not None:
        raise CampaignError("This person is already in the campaign.", status_code=409)

    member = CampaignMember(campaign_id=campaign.id, person_id=person_id, email_status="pending")
    db.add(member)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise CampaignError("This person is already in the campaign.", status_code=409) from exc
    db.refresh(member)
    return member


def remove_campaign_member(db: Session, user: User, campaign_id: int, member_id: int) -> None:
    campaign = _get_owned_campaign(db, user, campaign_id)
    member = db.scalar(
        select(CampaignMember).where(
            CampaignMember.id == member_id,
            CampaignMember.campaign_id == campaign.id,
        )
    )
    if member is None:
        raise CampaignError("Campaign member not found.", status_code=404)
    db.delete(member)
    db.commit()


def _get_owned_member(db: Session, user: User, campaign_id: int, member_id: int) -> CampaignMember:
    campaign = _get_owned_campaign(db, user, campaign_id)
    member = db.scalar(
        select(CampaignMember)
        .where(CampaignMember.id == member_id, CampaignMember.campaign_id == campaign.id)
        .options(
            selectinload(CampaignMember.person).selectinload(Person.jobs).selectinload(Employment.company),
            selectinload(CampaignMember.person).selectinload(Person.sources),
        )
    )
    if member is None:
        raise CampaignError("Campaign member not found.", status_code=404)
    return member


def update_member_email(
    db: Session,
    user: User,
    campaign_id: int,
    member_id: int,
    payload: UpdateMemberEmailRequest,
) -> CampaignMemberOut:
    member = _get_owned_member(db, user, campaign_id, member_id)
    member.email_subject = payload.email_subject
    member.email_body = payload.email_body
    if member.email_status in {None, "pending", "failed", "send_failed"}:
        member.email_status = "draft"
    if member.email_generated_at is None:
        member.email_generated_at = datetime.now(timezone.utc)
    member.email_send_error = None

    if member.latest_execution_id:
        execution = db.scalar(
            select(CampaignExecution).where(
                CampaignExecution.id == member.latest_execution_id,
                CampaignExecution.campaign_id == campaign_id,
            )
        )
        if execution is not None and execution.status == "draft_generated":
            execution.email_subject = payload.email_subject
            execution.email_body = payload.email_body

    db.commit()
    db.refresh(member)
    return _member_out(member)
