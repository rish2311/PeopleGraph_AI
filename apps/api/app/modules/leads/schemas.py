import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AddLeadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    person_id: int = Field(..., ge=1)


class ManualLeadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=1, max_length=255)
    headline: str | None = Field(None, max_length=255)
    company: str | None = Field(None, max_length=255)
    location: str | None = Field(None, max_length=255)
    email: str | None = Field(None, max_length=255)
    phone: str | None = Field(None, max_length=50)

    @field_validator("full_name", "headline", "company", "location", "phone")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        return cleaned or None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not cleaned:
            return None
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Enter a valid email address.")
        return cleaned


class LeadPersonOut(BaseModel):
    id: int
    full_name: str
    headline: str | None
    location: str | None
    email: str | None = None
    phone: str | None = None
    current_company: str | None
    source_count: int
    lead_id: int


class LeadListOut(BaseModel):
    total: int
    items: list[LeadPersonOut]


class LeadIdsOut(BaseModel):
    person_ids: list[int]


class AddLeadResponse(BaseModel):
    lead_id: int
    person_id: int
    message: str


class UpdateLeadRequest(ManualLeadRequest):
    """Same fields as manual create; used to edit a lead's person details."""


class LeadMutationResponse(BaseModel):
    lead_id: int
    person_id: int
    message: str
    person: LeadPersonOut | None = None
