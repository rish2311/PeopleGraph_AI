from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import User
from app.db.session import get_db
from app.modules.auth.deps import get_current_user
from app.modules.email_accounts.providers import PROVIDERS
from app.modules.email_accounts.schemas import EmailAccountListOut, EmailAccountOut, OAuthStartOut
from app.modules.email_accounts.service import (
    EmailAccountError,
    complete_oauth,
    disconnect_account,
    list_accounts,
    set_default_account,
    start_oauth,
)

router = APIRouter(prefix="/email-accounts", tags=["email-accounts"])


def _web_redirect(*, ok: bool, provider: str, message: str = "") -> RedirectResponse:
    base = settings.web_app_url.rstrip("/")
    if ok:
        return RedirectResponse(url=f"{base}/settings?email_connected={quote(provider)}", status_code=302)
    reason = quote(message or "Could not connect email account.")
    return RedirectResponse(
        url=f"{base}/settings?email_connect_error={reason}&provider={quote(provider)}",
        status_code=302,
    )


@router.get("", response_model=EmailAccountListOut)
def list_email_accounts(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> EmailAccountListOut:
    items = list_accounts(db, user)
    return EmailAccountListOut(total=len(items), items=items)


@router.post("/{account_id}/default", response_model=EmailAccountOut)
def make_default(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> EmailAccountOut:
    try:
        return set_default_account(db, user, account_id)
    except EmailAccountError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.delete("/{account_id}", status_code=204)
def delete_account(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    try:
        disconnect_account(db, user, account_id, cfg=settings)
    except EmailAccountError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/oauth/{provider}/start", response_model=OAuthStartOut)
def oauth_start(
    provider: str,
    user: User = Depends(get_current_user),
) -> OAuthStartOut:
    if provider not in PROVIDERS:
        raise HTTPException(status_code=400, detail="Unsupported provider.")
    try:
        authorize_url = start_oauth(user, provider, cfg=settings)
    except EmailAccountError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return OAuthStartOut(provider=provider, authorize_url=authorize_url)


@router.get("/oauth/{provider}/callback")
def oauth_callback(
    provider: str,
    code: str | None = Query(None),
    state: str | None = Query(None),
    error: str | None = Query(None),
    error_description: str | None = Query(None),
    db: Session = Depends(get_db),
):
    if provider not in PROVIDERS:
        return _web_redirect(ok=False, provider=provider, message="Unsupported provider.")
    if error:
        return _web_redirect(
            ok=False,
            provider=provider,
            message=error_description or error,
        )
    if not code or not state:
        return _web_redirect(ok=False, provider=provider, message="Missing OAuth code or state.")
    try:
        complete_oauth(db, provider=provider, code=code, state=state, cfg=settings)
    except EmailAccountError as exc:
        return _web_redirect(ok=False, provider=provider, message=exc.message)
    return _web_redirect(ok=True, provider=provider)
