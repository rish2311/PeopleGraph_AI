from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class EmailAccountOut(BaseModel):
    id: int
    provider: str
    email_address: str
    display_name: str | None = None
    is_default: bool
    created_at: datetime
    updated_at: datetime | None = None


class EmailAccountListOut(BaseModel):
    total: int
    items: list[EmailAccountOut]


class OAuthStartOut(BaseModel):
    provider: str
    authorize_url: str


class SendViaAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: int | None = Field(None, ge=1)
