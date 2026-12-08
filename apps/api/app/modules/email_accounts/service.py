"""CRUD + token lifecycle for connected mailboxes."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.db.models import User, UserEmailAccount
from app.modules.email_accounts.crypto import (
    CryptoError,
    decrypt_secret,
    encrypt_secret,
    sign_state,
    verify_state,
)
from app.modules.email_accounts.providers import (
    ProviderError,
    build_authorize_url,
    exchange_code,
    fetch_profile,
    missing_required_scopes,
    refresh_access_token,
    revoke_token,
    token_expiry,
)
from app.modules.email_accounts.schemas import EmailAccountOut


class EmailAccountError(Exception):
    def __init__(self, message: str, *, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _require_crypto_key(cfg: Settings) -> str:
    if not cfg.token_encryption_key.strip():
        raise EmailAccountError("TOKEN_ENCRYPTION_KEY is not configured.", status_code=503)
    return cfg.token_encryption_key


def _account_out(account: UserEmailAccount) -> EmailAccountOut:
    return EmailAccountOut(
        id=account.id,
        provider=account.provider,
        email_address=account.email_address,
        display_name=account.display_name,
        is_default=bool(account.is_default),
        created_at=account.created_at,
        updated_at=account.updated_at,
    )


def list_accounts(db: Session, user: User) -> list[EmailAccountOut]:
    rows = db.scalars(
        select(UserEmailAccount)
        .where(UserEmailAccount.user_id == user.id)
        .order_by(UserEmailAccount.is_default.desc(), UserEmailAccount.created_at.asc())
    ).all()
    return [_account_out(row) for row in rows]


def start_oauth(user: User, provider: str, *, cfg: Settings | None = None) -> str:
    cfg = cfg or default_settings
    secret = _require_crypto_key(cfg)
    try:
        state = sign_state(secret, {"user_id": user.id, "provider": provider})
        return build_authorize_url(cfg, provider, state)
    except ProviderError as exc:
        raise EmailAccountError(exc.message, status_code=exc.status_code) from exc
    except CryptoError as exc:
        raise EmailAccountError(exc.message, status_code=exc.status_code) from exc


def complete_oauth(
    db: Session,
    *,
    provider: str,
    code: str,
    state: str,
    cfg: Settings | None = None,
) -> EmailAccountOut:
    cfg = cfg or default_settings
    secret = _require_crypto_key(cfg)
    try:
        payload = verify_state(secret, state)
    except CryptoError as exc:
        raise EmailAccountError(exc.message, status_code=exc.status_code) from exc

    if payload.get("provider") != provider:
        raise EmailAccountError("OAuth provider mismatch.", status_code=400)
    user_id = payload.get("user_id")
    if not isinstance(user_id, int):
        raise EmailAccountError("Invalid OAuth state user.", status_code=400)

    user = db.get(User, user_id)
    if user is None:
        raise EmailAccountError("User not found for OAuth callback.", status_code=404)

    try:
        token_payload = exchange_code(cfg, provider, code)
        access_token = token_payload["access_token"]
        email_address, display_name = fetch_profile(provider, access_token)
    except ProviderError as exc:
        raise EmailAccountError(exc.message, status_code=exc.status_code) from exc

    refresh = token_payload.get("refresh_token")
    scopes = token_payload.get("scope")
    if isinstance(scopes, list):
        scopes = " ".join(scopes)

    missing = missing_required_scopes(provider, scopes)
    if missing:
        pretty = ", ".join(missing)
        if provider == "google":
            raise EmailAccountError(
                "Google connected without Gmail send permission. "
                "In Google Cloud: enable Gmail API, add scope "
                "https://www.googleapis.com/auth/gmail.send on the OAuth consent screen, "
                "add yourself as a Test user if the app is in Testing, then revoke PeopleGraph "
                "at https://myaccount.google.com/permissions and Connect Gmail again. "
                f"Missing: {pretty}",
                status_code=400,
            )
        raise EmailAccountError(
            "Outlook connected without Mail.Send permission. "
            f"Update the Entra app API permissions and reconnect. Missing: {pretty}",
            status_code=400,
        )

    existing = db.scalar(
        select(UserEmailAccount).where(
            UserEmailAccount.user_id == user.id,
            UserEmailAccount.provider == provider,
            UserEmailAccount.email_address == email_address,
        )
    )
    has_default = db.scalar(
        select(UserEmailAccount.id).where(
            UserEmailAccount.user_id == user.id,
            UserEmailAccount.is_default.is_(True),
        )
    )

    if existing is None:
        account = UserEmailAccount(
            user_id=user.id,
            provider=provider,
            email_address=email_address,
            display_name=display_name,
            access_token_enc=encrypt_secret(secret, access_token),
            refresh_token_enc=encrypt_secret(secret, refresh) if refresh else None,
            token_expires_at=token_expiry(token_payload),
            scopes=scopes,
            is_default=has_default is None,
        )
        db.add(account)
    else:
        account = existing
        account.display_name = display_name or account.display_name
        account.access_token_enc = encrypt_secret(secret, access_token)
        if refresh:
            account.refresh_token_enc = encrypt_secret(secret, refresh)
        account.token_expires_at = token_expiry(token_payload)
        account.scopes = scopes or account.scopes
        account.updated_at = datetime.now(timezone.utc)
        if has_default is None:
            account.is_default = True

    db.commit()
    db.refresh(account)
    return _account_out(account)


def set_default_account(db: Session, user: User, account_id: int) -> EmailAccountOut:
    account = db.scalar(
        select(UserEmailAccount).where(
            UserEmailAccount.id == account_id,
            UserEmailAccount.user_id == user.id,
        )
    )
    if account is None:
        raise EmailAccountError("Email account not found.", status_code=404)

    db.execute(
        update(UserEmailAccount)
        .where(UserEmailAccount.user_id == user.id)
        .values(is_default=False)
    )
    account.is_default = True
    account.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(account)
    return _account_out(account)


def disconnect_account(db: Session, user: User, account_id: int, *, cfg: Settings | None = None) -> None:
    cfg = cfg or default_settings
    account = db.scalar(
        select(UserEmailAccount).where(
            UserEmailAccount.id == account_id,
            UserEmailAccount.user_id == user.id,
        )
    )
    if account is None:
        raise EmailAccountError("Email account not found.", status_code=404)

    secret = cfg.token_encryption_key.strip()
    if secret:
        try:
            token = decrypt_secret(secret, account.access_token_enc)
            revoke_token(cfg, account.provider, token)
        except (CryptoError, ProviderError):
            pass

    was_default = account.is_default
    db.delete(account)
    db.flush()
    if was_default:
        replacement = db.scalar(
            select(UserEmailAccount)
            .where(UserEmailAccount.user_id == user.id)
            .order_by(UserEmailAccount.created_at.asc())
        )
        if replacement is not None:
            replacement.is_default = True
    db.commit()


def get_account_for_send(
    db: Session,
    user: User,
    account_id: int | None,
) -> UserEmailAccount:
    if account_id is not None:
        account = db.scalar(
            select(UserEmailAccount).where(
                UserEmailAccount.id == account_id,
                UserEmailAccount.user_id == user.id,
            )
        )
        if account is None:
            raise EmailAccountError("Email account not found.", status_code=404)
        return account

    account = db.scalar(
        select(UserEmailAccount).where(
            UserEmailAccount.user_id == user.id,
            UserEmailAccount.is_default.is_(True),
        )
    )
    if account is None:
        account = db.scalar(
            select(UserEmailAccount)
            .where(UserEmailAccount.user_id == user.id)
            .order_by(UserEmailAccount.created_at.asc())
        )
    if account is None:
        raise EmailAccountError(
            "Connect a Gmail or Outlook account in Profile before sending.",
            status_code=400,
        )
    return account


def get_valid_access_token(
    db: Session,
    account: UserEmailAccount,
    *,
    cfg: Settings | None = None,
) -> str:
    cfg = cfg or default_settings
    secret = _require_crypto_key(cfg)
    try:
        access = decrypt_secret(secret, account.access_token_enc)
    except CryptoError as exc:
        raise EmailAccountError(exc.message, status_code=exc.status_code) from exc

    expires_at = account.token_expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    still_valid = expires_at is None or expires_at > datetime.now(timezone.utc)
    if still_valid:
        return access

    if not account.refresh_token_enc:
        raise EmailAccountError("Mailbox session expired. Reconnect the account.", status_code=401)

    try:
        refresh = decrypt_secret(secret, account.refresh_token_enc)
        payload = refresh_access_token(cfg, account.provider, refresh)
    except (CryptoError, ProviderError) as exc:
        status = getattr(exc, "status_code", 401)
        raise EmailAccountError(str(getattr(exc, "message", exc)), status_code=status) from exc

    account.access_token_enc = encrypt_secret(secret, payload["access_token"])
    if payload.get("refresh_token"):
        account.refresh_token_enc = encrypt_secret(secret, payload["refresh_token"])
    account.token_expires_at = token_expiry(payload)
    account.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(account)
    return payload["access_token"]
