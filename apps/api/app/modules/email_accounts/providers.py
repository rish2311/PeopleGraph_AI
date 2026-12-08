"""Gmail and Microsoft Graph OAuth + send helpers."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import Settings

PROVIDERS = {"google", "microsoft"}

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GOOGLE_GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/gmail.send",
]
GOOGLE_REQUIRED_SCOPES = ("https://www.googleapis.com/auth/gmail.send",)


def _microsoft_auth_url(tenant: str) -> str:
    return f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize"


def _microsoft_token_url(tenant: str) -> str:
    return f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"


MICROSOFT_GRAPH_ME = "https://graph.microsoft.com/v1.0/me"
MICROSOFT_GRAPH_SEND = "https://graph.microsoft.com/v1.0/me/sendMail"
MICROSOFT_SCOPES = [
    "openid",
    "profile",
    "email",
    "offline_access",
    "User.Read",
    "Mail.Send",
]
MICROSOFT_REQUIRED_SCOPES = ("Mail.Send",)


def granted_scope_set(scopes: str | list[str] | None) -> set[str]:
    if scopes is None:
        return set()
    if isinstance(scopes, list):
        parts = scopes
    else:
        parts = scopes.replace(",", " ").split()
    return {part.strip() for part in parts if part.strip()}


def missing_required_scopes(provider: str, scopes: str | list[str] | None) -> list[str]:
    granted = granted_scope_set(scopes)
    required = GOOGLE_REQUIRED_SCOPES if provider == "google" else MICROSOFT_REQUIRED_SCOPES
    missing: list[str] = []
    for scope in required:
        if scope in granted:
            continue
        # Microsoft sometimes returns full URI forms.
        if any(scope in item or item.endswith(f"/{scope}") for item in granted):
            continue
        missing.append(scope)
    return missing


class ProviderError(Exception):
    def __init__(self, message: str, *, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def redirect_uri(cfg: Settings, provider: str) -> str:
    base = cfg.oauth_redirect_base_url.rstrip("/")
    return f"{base}/api/v1/email-accounts/oauth/{provider}/callback"


def ensure_provider_configured(cfg: Settings, provider: str) -> None:
    if provider not in PROVIDERS:
        raise ProviderError(f"Unsupported provider '{provider}'.", status_code=400)
    if provider == "google":
        if not cfg.google_oauth_client_id or not cfg.google_oauth_client_secret:
            raise ProviderError("Google OAuth is not configured.", status_code=503)
    else:
        if not cfg.microsoft_oauth_client_id or not cfg.microsoft_oauth_client_secret:
            raise ProviderError("Microsoft OAuth is not configured.", status_code=503)


def build_authorize_url(cfg: Settings, provider: str, state: str) -> str:
    ensure_provider_configured(cfg, provider)
    if provider == "google":
        params = {
            "client_id": cfg.google_oauth_client_id,
            "redirect_uri": redirect_uri(cfg, provider),
            "response_type": "code",
            "scope": " ".join(GOOGLE_SCOPES),
            "access_type": "offline",
            # Force a full consent screen so gmail.send is requested every connect.
            "prompt": "consent select_account",
            "state": state,
        }
        return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"

    params = {
        "client_id": cfg.microsoft_oauth_client_id,
        "redirect_uri": redirect_uri(cfg, provider),
        "response_type": "code",
        "response_mode": "query",
        "scope": " ".join(MICROSOFT_SCOPES),
        "state": state,
    }
    return f"{_microsoft_auth_url(cfg.microsoft_oauth_tenant)}?{urlencode(params)}"


def exchange_code(cfg: Settings, provider: str, code: str) -> dict[str, Any]:
    ensure_provider_configured(cfg, provider)
    if provider == "google":
        data = {
            "code": code,
            "client_id": cfg.google_oauth_client_id,
            "client_secret": cfg.google_oauth_client_secret,
            "redirect_uri": redirect_uri(cfg, provider),
            "grant_type": "authorization_code",
        }
        token_url = GOOGLE_TOKEN_URL
    else:
        data = {
            "code": code,
            "client_id": cfg.microsoft_oauth_client_id,
            "client_secret": cfg.microsoft_oauth_client_secret,
            "redirect_uri": redirect_uri(cfg, provider),
            "grant_type": "authorization_code",
        }
        token_url = _microsoft_token_url(cfg.microsoft_oauth_tenant)

    with httpx.Client(timeout=20.0) as client:
        response = client.post(token_url, data=data)
    if response.status_code >= 400:
        raise ProviderError(f"Token exchange failed ({response.status_code}).", status_code=400)
    payload = response.json()
    if not payload.get("access_token"):
        raise ProviderError("Token exchange did not return an access token.", status_code=400)
    return payload


def refresh_access_token(cfg: Settings, provider: str, refresh_token: str) -> dict[str, Any]:
    ensure_provider_configured(cfg, provider)
    if provider == "google":
        data = {
            "client_id": cfg.google_oauth_client_id,
            "client_secret": cfg.google_oauth_client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
        token_url = GOOGLE_TOKEN_URL
    else:
        data = {
            "client_id": cfg.microsoft_oauth_client_id,
            "client_secret": cfg.microsoft_oauth_client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
            "scope": " ".join(MICROSOFT_SCOPES),
        }
        token_url = _microsoft_token_url(cfg.microsoft_oauth_tenant)

    with httpx.Client(timeout=20.0) as client:
        response = client.post(token_url, data=data)
    if response.status_code >= 400:
        raise ProviderError("Could not refresh mailbox access token. Reconnect the account.", status_code=401)
    payload = response.json()
    if not payload.get("access_token"):
        raise ProviderError("Refresh did not return an access token.", status_code=401)
    return payload


def fetch_profile(provider: str, access_token: str) -> tuple[str, str | None]:
    headers = {"Authorization": f"Bearer {access_token}"}
    with httpx.Client(timeout=20.0) as client:
        if provider == "google":
            response = client.get(GOOGLE_USERINFO_URL, headers=headers)
        else:
            response = client.get(
                MICROSOFT_GRAPH_ME,
                headers=headers,
                params={"$select": "mail,userPrincipalName,displayName"},
            )
    if response.status_code >= 400:
        raise ProviderError("Could not load mailbox profile.", status_code=400)
    data = response.json()
    if provider == "google":
        email = (data.get("email") or "").strip()
        name = data.get("name")
    else:
        email = (data.get("mail") or data.get("userPrincipalName") or "").strip()
        name = data.get("displayName")
    if not email:
        raise ProviderError("Mailbox profile did not include an email address.", status_code=400)
    return email, name


def token_expiry(payload: dict[str, Any]) -> datetime | None:
    expires_in = payload.get("expires_in")
    if expires_in is None:
        return None
    try:
        seconds = int(expires_in)
    except (TypeError, ValueError):
        return None
    return datetime.now(timezone.utc) + timedelta(seconds=max(seconds - 60, 0))


def _build_mime(*, subject: str, body: str, to_email: str, from_email: str) -> str:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = from_email
    message["To"] = to_email
    message.set_content(body)
    return message.as_string()


def send_email(
    *,
    provider: str,
    access_token: str,
    from_email: str,
    to_email: str,
    subject: str,
    body: str,
) -> None:
    headers = {"Authorization": f"Bearer {access_token}"}
    with httpx.Client(timeout=30.0) as client:
        if provider == "google":
            raw = _build_mime(subject=subject, body=body, to_email=to_email, from_email=from_email)
            encoded = base64.urlsafe_b64encode(raw.encode("utf-8")).decode("utf-8").rstrip("=")
            response = client.post(
                GOOGLE_GMAIL_SEND_URL,
                headers={**headers, "Content-Type": "application/json"},
                json={"raw": encoded},
            )
        else:
            response = client.post(
                MICROSOFT_GRAPH_SEND,
                headers={**headers, "Content-Type": "application/json"},
                json={
                    "message": {
                        "subject": subject,
                        "body": {"contentType": "Text", "content": body},
                        "toRecipients": [{"emailAddress": {"address": to_email}}],
                    },
                    "saveToSentItems": True,
                },
            )
    if response.status_code >= 400:
        detail = response.text[:300] if response.text else f"status {response.status_code}"
        raise ProviderError(f"Mailbox provider rejected send: {detail}", status_code=502)


def revoke_token(cfg: Settings, provider: str, token: str) -> None:
    try:
        with httpx.Client(timeout=10.0) as client:
            if provider == "google":
                client.post(GOOGLE_REVOKE_URL, params={"token": token})
            # Microsoft does not expose a simple revoke for confidential apps without admin consent.
    except httpx.HTTPError:
        return
