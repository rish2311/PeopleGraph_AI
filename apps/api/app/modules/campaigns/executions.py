"""Campaign outreach execution lifecycle (CRM ↔ n8n)."""

from __future__ import annotations

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, settings
from app.db.models import Campaign, CampaignExecution, CampaignMember, Employment, Person, User
from app.db.session import SessionLocal
from app.modules.campaigns.schemas import (
    CampaignExecutionOut,
    ExecutionListOut,
    GeneratedEmailOut,
    RunCampaignOut,
    TriggerExecutionsRequest,
)
from app.modules.campaigns.snapshot import (
    campaign_config_for_n8n,
    campaign_config_snapshot,
    effective_system_prompt,
    lead_payload,
    sender_payload,
)
from app.modules.campaigns.email_generator import generate_email_for_execution
from app.modules.n8n.client import N8nClient, N8nConfigError, N8nDispatchError

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {"queued", "dispatched", "researching", "generating"}
TERMINAL_SUCCESS = {"draft_generated"}
TERMINAL_FAILURE = {"failed"}


class ExecutionError(Exception):
    def __init__(self, message: str, *, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _execution_out(execution: CampaignExecution) -> CampaignExecutionOut:
    return CampaignExecutionOut(
        id=execution.id,
        campaign_id=execution.campaign_id,
        member_id=execution.member_id,
        person_id=execution.person_id,
        status=execution.status,
        config_version=execution.config_version,
        email_subject=execution.email_subject,
        email_body=execution.email_body,
        personalization_rationale=execution.personalization_rationale,
        research_summary=execution.research_summary,
        research_sources=execution.research_sources,
        error_code=execution.error_code,
        error_message=execution.error_message,
        retryable=execution.retryable,
        dispatch_attempts=execution.dispatch_attempts,
        n8n_execution_ref=execution.n8n_execution_ref,
        created_at=execution.created_at,
        dispatched_at=execution.dispatched_at,
        completed_at=execution.completed_at,
    )


def _get_owned_campaign(db: Session, user: User, campaign_id: int) -> Campaign:
    campaign = db.scalar(select(Campaign).where(Campaign.id == campaign_id, Campaign.user_id == user.id))
    if campaign is None:
        raise ExecutionError("Campaign not found.", status_code=404)
    return campaign


def _member_with_person(db: Session, campaign_id: int, member_id: int) -> CampaignMember:
    member = db.scalar(
        select(CampaignMember)
        .where(CampaignMember.campaign_id == campaign_id, CampaignMember.id == member_id)
        .options(
            selectinload(CampaignMember.person).selectinload(Person.jobs).selectinload(Employment.company),
            selectinload(CampaignMember.person).selectinload(Person.sources),
        )
    )
    if member is None:
        raise ExecutionError("Campaign member not found.", status_code=404)
    return member


def _active_execution(db: Session, member_id: int) -> CampaignExecution | None:
    return db.scalar(
        select(CampaignExecution)
        .where(
            CampaignExecution.member_id == member_id,
            CampaignExecution.status.in_(tuple(ACTIVE_STATUSES)),
        )
        .order_by(CampaignExecution.created_at.desc())
    )


def _build_request_payload(
    *,
    execution: CampaignExecution,
    user: User,
    person: Person,
    cfg: Settings,
) -> dict[str, Any]:
    """Build the n8n webhook body from the immutable execution snapshot.

    Trusted application config (`system_prompt`, `campaign_config`) is kept
    separate from untrusted lead/research content.
    """
    snapshot = dict(execution.config_snapshot or {})
    campaign_config = campaign_config_for_n8n(snapshot)
    system_prompt = effective_system_prompt(snapshot, cfg=cfg)
    callback_url = f"{cfg.n8n_public_api_base_url.rstrip('/')}/api/v1/webhooks/n8n/campaign-executions"
    return {
        "execution": {
            "execution_id": execution.id,
            "campaign_id": execution.campaign_id,
            "member_id": execution.member_id,
            "lead_id": person.id,
            "person_id": person.id,
            "user_id": user.id,
            "workspace_id": user.id,
            "config_version": execution.config_version,
            "mode": "draft",
            "callback_url": callback_url,
            "idempotency_key": execution.idempotency_key,
        },
        # Explicit top-level prompt for n8n LLM system-message mapping.
        "system_prompt": system_prompt,
        # Structured campaign settings from the execution snapshot only.
        "campaign_config": campaign_config,
        # Backward-compatible alias of the frozen snapshot.
        "campaign": snapshot,
        "lead": lead_payload(person),
        "sender": sender_payload(user),
        "settings": {
            "generate_draft_only": True,
            "auto_send": False,
            "email_sending_mode": campaign_config.get("email_sending_mode") or "require_approval",
            "system_prompt_source": (
                "campaign" if (snapshot.get("system_prompt") or "").strip() else "platform_default"
            ),
        },
    }


def _supersede_active_executions(db: Session, member_id: int) -> None:
    """Mark in-flight jobs as superseded so regenerate can proceed cleanly."""
    rows = db.scalars(
        select(CampaignExecution).where(
            CampaignExecution.member_id == member_id,
            CampaignExecution.status.in_(tuple(ACTIVE_STATUSES)),
        )
    ).all()
    now = _utcnow()
    for row in rows:
        row.status = "failed"
        row.error_code = "superseded"
        row.error_message = "Superseded by a newer regenerate request."
        row.retryable = False
        row.completed_at = now


def _create_execution_row(
    db: Session,
    *,
    campaign: Campaign,
    member: CampaignMember,
    user: User,
    force: bool,
) -> CampaignExecution:
    existing = _active_execution(db, member.id)
    if existing is not None and not force:
        raise ExecutionError(
            "An outreach generation is already in progress for this lead.",
            status_code=409,
        )
    if force and existing is not None:
        _supersede_active_executions(db, member.id)

    snapshot = campaign_config_snapshot(campaign)
    execution_id = str(uuid.uuid4())
    idempotency_key = f"{campaign.id}:{member.id}:{campaign.config_version}:{execution_id}"
    execution = CampaignExecution(
        id=execution_id,
        campaign_id=campaign.id,
        member_id=member.id,
        person_id=member.person_id,
        user_id=user.id,
        idempotency_key=idempotency_key,
        status="queued",
        config_version=campaign.config_version,
        config_snapshot=snapshot,
        dispatch_attempts=0,
        retryable=False,
    )
    db.add(execution)
    member.latest_execution_id = execution.id
    member.email_status = "queued"
    db.flush()
    return execution


def queue_member_execution(
    db: Session,
    user: User,
    campaign_id: int,
    member_id: int,
    *,
    force: bool = False,
    cfg: Settings | None = None,
) -> CampaignExecutionOut:
    campaign = _get_owned_campaign(db, user, campaign_id)
    member = _member_with_person(db, campaign.id, member_id)
    execution = _create_execution_row(db, campaign=campaign, member=member, user=user, force=force)
    db.commit()
    execution_id = execution.id

    # Immediate dispatch for single-lead triggers (still async completion via callback).
    dispatch_execution(execution_id, cfg=cfg or settings)
    db.expire_all()
    refreshed = db.get(CampaignExecution, execution_id)
    assert refreshed is not None
    return _execution_out(refreshed)


def queue_campaign_executions(
    db: Session,
    user: User,
    campaign_id: int,
    payload: TriggerExecutionsRequest | None = None,
    *,
    cfg: Settings | None = None,
) -> RunCampaignOut:
    campaign = _get_owned_campaign(db, user, campaign_id)
    payload = payload or TriggerExecutionsRequest()

    query = (
        select(CampaignMember)
        .where(CampaignMember.campaign_id == campaign.id)
        .options(
            selectinload(CampaignMember.person).selectinload(Person.jobs).selectinload(Employment.company),
            selectinload(CampaignMember.person).selectinload(Person.sources),
        )
        .order_by(CampaignMember.id)
    )
    members = list(db.scalars(query).unique().all())
    if payload.member_ids:
        wanted = set(payload.member_ids)
        members = [m for m in members if m.id in wanted]
        missing = wanted - {m.id for m in members}
        if missing:
            raise ExecutionError("One or more selected members are not part of this campaign.", status_code=400)

    if not members:
        raise ExecutionError("Add at least one lead before running the campaign.", status_code=400)

    created: list[CampaignExecution] = []
    skipped = 0
    for member in members:
        try:
            created.append(
                _create_execution_row(
                    db,
                    campaign=campaign,
                    member=member,
                    user=user,
                    force=payload.force,
                )
            )
        except ExecutionError as exc:
            if exc.status_code == 409 and not payload.force:
                skipped += 1
                continue
            raise

    if not created and skipped:
        raise ExecutionError(
            "All selected leads already have an outreach generation in progress.",
            status_code=409,
        )
    if not created:
        raise ExecutionError("No eligible leads to execute.", status_code=400)

    campaign.status = "active"
    db.commit()
    for execution in created:
        db.refresh(execution)

    execution_ids = [e.id for e in created]
    # Caller should schedule background dispatch for these ids.
    return RunCampaignOut(
        campaign_id=campaign.id,
        status=campaign.status,
        queued_count=len(created),
        skipped_count=skipped,
        generated_count=0,
        failed_count=0,
        execution_ids=execution_ids,
        results=[],
        message=(
            f"Queued {len(created)} outreach job{'s' if len(created) != 1 else ''} for n8n."
            + (f" Skipped {skipped} already in progress." if skipped else "")
        ),
    )


def build_dispatch_payload(db: Session, execution: CampaignExecution, cfg: Settings) -> dict[str, Any]:
    # Ownership/existence of the campaign is validated at queue time. Dispatch
    # deliberately does not re-read live campaign config fields — only the
    # execution snapshot is used for prompts/settings.
    if db.get(Campaign, execution.campaign_id) is None:
        raise ExecutionError("Execution references missing campaign.", status_code=500)
    user = db.get(User, execution.user_id)
    person = db.scalar(
        select(Person)
        .where(Person.id == execution.person_id)
        .options(
            selectinload(Person.jobs).selectinload(Employment.company),
            selectinload(Person.sources),
        )
    )
    if user is None or person is None:
        raise ExecutionError("Execution references missing user or person.", status_code=500)
    return _build_request_payload(
        execution=execution,
        user=user,
        person=person,
        cfg=cfg,
    )


def _should_use_gemini(cfg: Settings) -> bool:
    mode = (cfg.email_generation_provider or "auto").strip().lower()
    if mode == "gemini":
        return True
    if mode == "n8n":
        return False
    return bool(cfg.gemini_api_key.strip()) and not bool(cfg.n8n_webhook_url.strip())


def dispatch_execution(execution_id: str, *, cfg: Settings | None = None) -> None:
    """Execute a single queued email generation job via Gemini (default) or n8n."""
    active_cfg = cfg or settings
    with SessionLocal() as db:
        execution = db.get(CampaignExecution, execution_id)
        if execution is None:
            return
        if execution.status == "failed" and execution.retryable:
            execution.status = "queued"
            execution.completed_at = None
            execution.error_code = None
            execution.error_message = None
            db.commit()
        elif execution.status != "queued":
            return

        if _should_use_gemini(active_cfg):
            execution.dispatch_attempts += 1
            execution.status = "generating"
            execution.dispatched_at = _utcnow()
            db.commit()
            try:
                generated = generate_email_for_execution(db, execution, cfg=active_cfg)
                now = _utcnow()
                execution.status = "draft_generated"
                execution.email_subject = generated.subject[:500]
                execution.email_body = generated.body
                execution.personalization_rationale = generated.personalization_rationale
                execution.research_summary = generated.research_summary
                execution.completed_at = now
                execution.error_code = None
                execution.error_message = None
                execution.retryable = False
                member = db.get(CampaignMember, execution.member_id)
                if member is not None:
                    member.email_subject = generated.subject[:500]
                    member.email_body = generated.body
                    member.email_status = "generated"
                    member.email_generated_at = now
                    member.latest_execution_id = execution.id
                db.commit()
                return
            except Exception as exc:
                db.rollback()
                execution = db.get(CampaignExecution, execution_id)
                if execution is not None:
                    execution.status = "failed"
                    execution.error_code = "gemini_generation_failed"
                    execution.error_message = _sanitize_error(str(exc))
                    execution.retryable = True
                    execution.completed_at = _utcnow()
                    member = db.get(CampaignMember, execution.member_id)
                    if member is not None:
                        member.email_status = "failed"
                    db.commit()
                logger.warning("Gemini email generation failed for execution=%s: %s", execution_id, exc)
                return

        max_attempts = max(1, active_cfg.n8n_dispatch_max_attempts)
        client = N8nClient(active_cfg)

        while execution.dispatch_attempts < max_attempts:
            execution.dispatch_attempts += 1
            try:
                payload = build_dispatch_payload(db, execution, active_cfg)
                execution.request_payload = {
                    "execution": payload["execution"],
                    "system_prompt": payload["system_prompt"],
                    "campaign_config": payload["campaign_config"],
                    "settings": payload["settings"],
                    # Omit full lead PII from stored request metadata beyond ids.
                    "lead": {
                        "person_id": payload["lead"]["person_id"],
                        "full_name": payload["lead"]["full_name"],
                    },
                }
                result = client.dispatch(payload)
                execution.status = "dispatched"
                execution.dispatched_at = _utcnow()
                execution.n8n_execution_ref = result.n8n_execution_ref
                execution.error_code = None
                execution.error_message = None
                execution.retryable = False
                member = db.get(CampaignMember, execution.member_id)
                if member is not None:
                    member.email_status = "dispatched"
                db.commit()
                return
            except N8nConfigError as exc:
                execution.status = "failed"
                execution.error_code = "n8n_not_configured"
                execution.error_message = str(exc)
                execution.retryable = False
                execution.completed_at = _utcnow()
                member = db.get(CampaignMember, execution.member_id)
                if member is not None:
                    member.email_status = "failed"
                db.commit()
                return
            except N8nDispatchError as exc:
                execution.error_code = "n8n_dispatch_failed"
                execution.error_message = str(exc)
                execution.retryable = exc.retryable
                if not exc.retryable or execution.dispatch_attempts >= max_attempts:
                    execution.status = "failed"
                    execution.completed_at = _utcnow()
                    member = db.get(CampaignMember, execution.member_id)
                    if member is not None:
                        member.email_status = "failed"
                    db.commit()
                    return
                db.commit()
                continue
            except Exception as exc:  # noqa: BLE001
                logger.exception("Unexpected dispatch failure execution_id=%s", execution_id)
                execution.status = "failed"
                execution.error_code = "internal_error"
                execution.error_message = "Unexpected error while dispatching to n8n."
                execution.retryable = True
                execution.completed_at = _utcnow()
                member = db.get(CampaignMember, execution.member_id)
                if member is not None:
                    member.email_status = "failed"
                db.commit()
                # Keep original exception out of logs of PII; re-raise not needed for background.
                _ = exc
                return


def dispatch_executions_concurrently(execution_ids: list[str], *, cfg: Settings | None = None) -> None:
    active_cfg = cfg or settings
    workers = max(1, min(active_cfg.n8n_bulk_concurrency, len(execution_ids) or 1))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(dispatch_execution, eid, cfg=active_cfg) for eid in execution_ids]
        for future in as_completed(futures):
            try:
                future.result()
            except Exception:  # noqa: BLE001
                logger.exception("Background n8n dispatch worker failed")


def list_campaign_executions(db: Session, user: User, campaign_id: int) -> ExecutionListOut:
    campaign = _get_owned_campaign(db, user, campaign_id)
    rows = db.scalars(
        select(CampaignExecution)
        .where(CampaignExecution.campaign_id == campaign.id)
        .order_by(CampaignExecution.created_at.desc())
    ).all()
    items = [_execution_out(row) for row in rows]
    return ExecutionListOut(total=len(items), items=items)


def get_campaign_execution(
    db: Session, user: User, campaign_id: int, execution_id: str
) -> CampaignExecutionOut:
    campaign = _get_owned_campaign(db, user, campaign_id)
    execution = db.scalar(
        select(CampaignExecution).where(
            CampaignExecution.id == execution_id,
            CampaignExecution.campaign_id == campaign.id,
        )
    )
    if execution is None:
        raise ExecutionError("Execution not found.", status_code=404)
    return _execution_out(execution)


def process_n8n_callback(db: Session, payload: dict[str, Any]) -> CampaignExecutionOut:
    execution_id = str(payload.get("execution_id") or "").strip()
    if not execution_id:
        raise ExecutionError("execution_id is required.", status_code=400)

    execution = db.get(CampaignExecution, execution_id)
    if execution is None:
        raise ExecutionError("Execution not found.", status_code=404)

    campaign_id = payload.get("campaign_id")
    member_id = payload.get("member_id")
    lead_id = payload.get("lead_id") or payload.get("person_id")
    if campaign_id is not None and int(campaign_id) != execution.campaign_id:
        raise ExecutionError("campaign_id does not match this execution.", status_code=400)
    if member_id is not None and int(member_id) != execution.member_id:
        raise ExecutionError("member_id does not match this execution.", status_code=400)
    if lead_id is not None and int(lead_id) != execution.person_id:
        raise ExecutionError("lead_id does not match this execution.", status_code=400)

    status = str(payload.get("status") or "").strip().lower()
    if status in {"draft_generated", "completed", "success", "generated"}:
        status = "draft_generated"
    elif status in {"failed", "error", "failure"}:
        status = "failed"
    elif status in ACTIVE_STATUSES:
        pass
    else:
        raise ExecutionError("Unsupported callback status.", status_code=400)

    # Ignore late callbacks for jobs that were superseded by regenerate.
    if execution.error_code == "superseded":
        return _execution_out(execution)

    # Idempotent success/failure: already terminal with same outcome → no-op.
    if execution.status in TERMINAL_SUCCESS and status == "draft_generated":
        return _execution_out(execution)
    if execution.status in TERMINAL_FAILURE and status == "failed":
        return _execution_out(execution)
    if execution.status in TERMINAL_SUCCESS and status == "failed":
        raise ExecutionError("Execution already completed successfully.", status_code=409)

    completed_raw = payload.get("completed_at")
    completed_at = _utcnow()
    if isinstance(completed_raw, str) and completed_raw.strip():
        try:
            completed_at = datetime.fromisoformat(completed_raw.replace("Z", "+00:00"))
        except ValueError:
            completed_at = _utcnow()

    member = db.get(CampaignMember, execution.member_id)
    is_latest = member is None or member.latest_execution_id in (None, execution.id)

    if status == "draft_generated":
        subject = str(payload.get("email_subject") or "").strip()
        body = str(payload.get("email_body") or "").strip()
        if not subject or not body:
            raise ExecutionError("email_subject and email_body are required for successful callbacks.", status_code=400)

        execution.status = "draft_generated"
        execution.email_subject = subject[:500]
        execution.email_body = body
        execution.personalization_rationale = _optional_text(payload.get("personalization_rationale"))
        execution.research_summary = _optional_text(payload.get("research_summary"))
        sources = payload.get("research_sources")
        execution.research_sources = sources if isinstance(sources, list) else None
        execution.n8n_execution_ref = _optional_text(payload.get("n8n_execution_ref")) or execution.n8n_execution_ref
        execution.error_code = None
        execution.error_message = None
        execution.retryable = False
        execution.completed_at = completed_at
        if member is not None and is_latest:
            member.email_subject = execution.email_subject
            member.email_body = execution.email_body
            member.email_status = "draft"
            member.email_generated_at = completed_at
            member.latest_execution_id = execution.id
    elif status in ACTIVE_STATUSES:
        execution.status = status
        if member is not None and is_latest:
            member.email_status = status
    else:
        execution.status = "failed"
        execution.error_code = _optional_text(payload.get("error_code")) or "generation_failed"
        execution.error_message = _sanitize_error(_optional_text(payload.get("error_message")) or "Generation failed.")
        retryable = payload.get("retryable")
        execution.retryable = bool(retryable) if retryable is not None else True
        execution.completed_at = completed_at
        execution.n8n_execution_ref = _optional_text(payload.get("n8n_execution_ref")) or execution.n8n_execution_ref
        if member is not None and is_latest:
            member.email_status = "failed"
            member.latest_execution_id = execution.id

    db.commit()
    db.refresh(execution)
    return _execution_out(execution)


def execution_to_generated_email(db: Session, execution: CampaignExecutionOut | CampaignExecution) -> GeneratedEmailOut:
    if isinstance(execution, CampaignExecutionOut):
        person = db.get(Person, execution.person_id)
        full_name = person.full_name if person else ""
        return GeneratedEmailOut(
            member_id=execution.member_id,
            person_id=execution.person_id,
            full_name=full_name,
            email_subject=execution.email_subject or "",
            email_body=execution.email_body or "",
            email_status=execution.status,
            email_generated_at=execution.completed_at,
            execution_id=execution.id,
        )
    person = db.get(Person, execution.person_id)
    return GeneratedEmailOut(
        member_id=execution.member_id,
        person_id=execution.person_id,
        full_name=person.full_name if person else "",
        email_subject=execution.email_subject or "",
        email_body=execution.email_body or "",
        email_status=execution.status,
        email_generated_at=execution.completed_at,
        execution_id=execution.id,
    )


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _sanitize_error(message: str) -> str:
    # Keep user-facing errors short and free of obvious secrets.
    cleaned = " ".join(message.split())
    lowered = cleaned.lower()
    for token in ("bearer ", "api_key", "apikey", "password", "secret"):
        if token in lowered:
            return "Generation failed due to a provider error."
    return cleaned[:1000]
