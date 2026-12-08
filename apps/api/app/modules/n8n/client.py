"""HTTP client for dispatching campaign outreach jobs to n8n."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


class N8nConfigError(RuntimeError):
    """Raised when n8n integration settings are missing or invalid."""


class N8nDispatchError(RuntimeError):
    """Raised when n8n rejects or cannot accept a dispatch request."""

    def __init__(self, message: str, *, retryable: bool = True, status_code: int | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.status_code = status_code


@dataclass(frozen=True)
class N8nDispatchResult:
    accepted: bool
    n8n_execution_ref: str | None = None
    raw_status_code: int | None = None


class N8nClient:
    def __init__(self, cfg: Settings):
        self.cfg = cfg

    def _require_webhook(self) -> str:
        url = (self.cfg.n8n_webhook_url or "").strip()
        if not url:
            raise N8nConfigError(
                "N8N_WEBHOOK_URL is not configured. Set it to the n8n webhook that accepts outreach jobs."
            )
        return url

    def dispatch(self, payload: dict[str, Any]) -> N8nDispatchResult:
        url = self._require_webhook()
        headers = {
            "Content-Type": "application/json",
            "X-PeopleGraph-Execution-Id": str(payload.get("execution", {}).get("execution_id", "")),
        }
        secret = (self.cfg.n8n_webhook_secret or "").strip()
        if secret:
            headers["Authorization"] = f"Bearer {secret}"

        execution_id = payload.get("execution", {}).get("execution_id")
        try:
            response = httpx.post(
                url,
                json=payload,
                headers=headers,
                timeout=self.cfg.n8n_http_timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            logger.warning("n8n dispatch timeout execution_id=%s", execution_id)
            raise N8nDispatchError("n8n dispatch timed out.", retryable=True) from exc
        except httpx.HTTPError as exc:
            logger.warning("n8n dispatch transport error execution_id=%s", execution_id)
            raise N8nDispatchError("n8n dispatch failed due to a network error.", retryable=True) from exc

        if response.status_code >= 500:
            raise N8nDispatchError(
                f"n8n returned server error ({response.status_code}).",
                retryable=True,
                status_code=response.status_code,
            )
        if response.status_code >= 400:
            raise N8nDispatchError(
                f"n8n rejected the dispatch ({response.status_code}).",
                retryable=False,
                status_code=response.status_code,
            )

        ref: str | None = None
        try:
            body = response.json()
            if isinstance(body, dict):
                raw_ref = body.get("executionId") or body.get("id") or body.get("n8n_execution_ref")
                if raw_ref is not None:
                    ref = str(raw_ref)
        except ValueError:
            ref = None

        logger.info(
            "n8n dispatch accepted execution_id=%s status=%s",
            execution_id,
            response.status_code,
        )
        return N8nDispatchResult(accepted=True, n8n_execution_ref=ref, raw_status_code=response.status_code)
