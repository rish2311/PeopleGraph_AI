"""Send campaign drafts via the user's connected mailbox."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, settings as default_settings
from app.db.models import CampaignMember, Employment, Person, User
from app.modules.campaigns.schemas import (
    SendCampaignEmailsRequest,
    SendCampaignOut,
    SendMemberResultOut,
)
from app.modules.campaigns.service import CampaignError, _get_owned_campaign, _get_owned_member
from app.modules.email_accounts.providers import ProviderError, send_email
from app.modules.email_accounts.service import (
    EmailAccountError,
    get_account_for_send,
    get_valid_access_token,
)


def _result(
    member: CampaignMember,
    *,
    status: str,
    error: str | None = None,
) -> SendMemberResultOut:
    person = member.person
    return SendMemberResultOut(
        member_id=member.id,
        person_id=member.person_id,
        full_name=person.full_name if person else "",
        status=status,
        error=error,
        email_status=member.email_status,
    )


def send_member_email(
    db: Session,
    user: User,
    campaign_id: int,
    member_id: int,
    *,
    account_id: int | None = None,
    force: bool = False,
    cfg: Settings | None = None,
) -> SendMemberResultOut:
    cfg = cfg or default_settings
    member = _get_owned_member(db, user, campaign_id, member_id)
    return _send_one(db, user, member, account_id=account_id, force=force, cfg=cfg)


def send_campaign_emails(
    db: Session,
    user: User,
    campaign_id: int,
    payload: SendCampaignEmailsRequest | None = None,
    *,
    cfg: Settings | None = None,
) -> SendCampaignOut:
    cfg = cfg or default_settings
    campaign = _get_owned_campaign(db, user, campaign_id)
    body = payload or SendCampaignEmailsRequest()

    query = (
        select(CampaignMember)
        .where(CampaignMember.campaign_id == campaign.id)
        .options(
            selectinload(CampaignMember.person).selectinload(Person.jobs).selectinload(Employment.company),
            selectinload(CampaignMember.person).selectinload(Person.sources),
        )
        .order_by(CampaignMember.id.asc())
    )
    members = list(db.scalars(query).unique().all())
    if body.member_ids:
        wanted = set(body.member_ids)
        members = [m for m in members if m.id in wanted]

    results: list[SendMemberResultOut] = []
    sent = failed = skipped = 0
    for member in members:
        outcome = _send_one(
            db,
            user,
            member,
            account_id=body.account_id,
            force=body.force,
            cfg=cfg,
        )
        results.append(outcome)
        if outcome.status == "sent":
            sent += 1
        elif outcome.status == "skipped":
            skipped += 1
        else:
            failed += 1

    message = f"Sent {sent}, failed {failed}, skipped {skipped}."
    return SendCampaignOut(
        campaign_id=campaign.id,
        sent_count=sent,
        failed_count=failed,
        skipped_count=skipped,
        results=results,
        message=message,
    )


def _send_one(
    db: Session,
    user: User,
    member: CampaignMember,
    *,
    account_id: int | None,
    force: bool,
    cfg: Settings,
) -> SendMemberResultOut:
    person = member.person
    if not member.email_subject or not member.email_body:
        return _result(member, status="skipped", error="No draft to send.")
    if not person or not (person.email or "").strip():
        return _result(member, status="skipped", error="Lead has no email address.")
    if member.email_status == "sent" and not force:
        return _result(member, status="skipped", error="Already sent.")

    try:
        account = get_account_for_send(db, user, account_id)
        access_token = get_valid_access_token(db, account, cfg=cfg)
        send_email(
            provider=account.provider,
            access_token=access_token,
            from_email=account.email_address,
            to_email=person.email.strip(),
            subject=member.email_subject,
            body=member.email_body,
        )
    except (EmailAccountError, ProviderError, CampaignError) as exc:
        message = getattr(exc, "message", str(exc))
        member.email_status = "send_failed"
        member.email_send_error = message
        db.commit()
        db.refresh(member)
        return _result(member, status="failed", error=message)
    except Exception as exc:  # noqa: BLE001 — surface provider/network surprises as send failures
        message = str(exc) or "Unexpected send failure."
        member.email_status = "send_failed"
        member.email_send_error = message
        db.commit()
        db.refresh(member)
        return _result(member, status="failed", error=message)

    member.email_status = "sent"
    member.email_sent_at = datetime.now(timezone.utc)
    member.email_send_error = None
    db.commit()
    db.refresh(member)
    return _result(member, status="sent")
