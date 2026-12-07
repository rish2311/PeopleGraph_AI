"""Authenticated n8n → CRM callback endpoints."""

from __future__ import annotations

import hmac
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.modules.campaigns.executions import ExecutionError, process_n8n_callback
from app.modules.campaigns.schemas import CampaignExecutionOut, N8nCallbackRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks/n8n", tags=["webhooks"])


def _extract_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def verify_n8n_callback(
    authorization: Annotated[str | None, Header()] = None,
    x_n8n_signature: Annotated[str | None, Header(alias="X-N8N-Signature")] = None,
    x_webhook_secret: Annotated[str | None, Header(alias="X-Webhook-Secret")] = None,
    x_callback_secret: Annotated[str | None, Header(alias="X-Callback-Secret")] = None,
) -> None:
    expected = (settings.n8n_callback_secret or "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="N8N_CALLBACK_SECRET is not configured on the CRM.",
        )

    candidates = [
        _extract_bearer(authorization),
        (x_n8n_signature or "").strip() or None,
        (x_webhook_secret or "").strip() or None,
        (x_callback_secret or "").strip() or None,
    ]
    for provided in candidates:
        if provided and hmac.compare_digest(provided, expected):
            return
    raise HTTPException(status_code=401, detail="Invalid webhook authentication.")


@router.post("/campaign-executions", response_model=CampaignExecutionOut)
def campaign_execution_callback(
    payload: N8nCallbackRequest,
    db: Session = Depends(get_db),
    _: None = Depends(verify_n8n_callback),
) -> CampaignExecutionOut:
    try:
        result = process_n8n_callback(db, payload.model_dump())
    except ExecutionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    logger.info(
        "n8n callback processed execution_id=%s status=%s",
        result.id,
        result.status,
    )
    return result
