from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

OBJECTIVES = {
    "book_demo",
    "generate_leads",
    "reengage_prospects",
    "partnership",
    "other",
}
TONE_STYLES = {"professional", "friendly", "conversational", "persuasive"}
EMAIL_LENGTHS = {"short", "medium", "long"}
SENDING_MODES = {"automatic", "require_approval"}
STATUSES = {"draft", "active", "archived"}


def _strip_single_line(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned or None


def _strip_multiline(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _normalize_choice(value: str | None, allowed: set[str], label: str) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().lower().replace(" ", "_").replace("-", "_")
    aliases = {
        "book_a_demo": "book_demo",
        "generate_leads": "generate_leads",
        "re_engage_prospects": "reengage_prospects",
        "reengage": "reengage_prospects",
        "require_approval": "require_approval",
    }
    cleaned = aliases.get(cleaned, cleaned)
    if cleaned not in allowed:
        raise ValueError(f"{label} must be one of: {', '.join(sorted(allowed))}.")
    return cleaned


class CampaignCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(None, max_length=4000)
    objective: str | None = Field(None, max_length=64)
    target_audience: str | None = Field(None, max_length=2000)
    product_service_context: str | None = Field(None, max_length=4000)
    value_proposition: str | None = Field(None, max_length=4000)
    system_prompt: str | None = Field(None, max_length=8000)
    tone_style: str | None = Field(None, max_length=64)
    personalization_instructions: str | None = Field(None, max_length=4000)
    research_instructions: str | None = Field(None, max_length=4000)
    restrictions: str | None = Field(None, max_length=4000)
    research_config: dict[str, Any] | None = None
    email_length: str | None = Field(None, max_length=32)
    call_to_action: str | None = Field(None, max_length=2000)
    email_sending_mode: str | None = Field(None, max_length=32)
    status: str = Field("draft", max_length=32)

    @field_validator("name", "target_audience", "call_to_action")
    @classmethod
    def strip_single(cls, value: str | None) -> str | None:
        return _strip_single_line(value)

    @field_validator(
        "description",
        "product_service_context",
        "value_proposition",
        "system_prompt",
        "personalization_instructions",
        "research_instructions",
        "restrictions",
    )
    @classmethod
    def strip_multi(cls, value: str | None) -> str | None:
        return _strip_multiline(value)

    @field_validator("objective")
    @classmethod
    def validate_objective(cls, value: str | None) -> str | None:
        return _normalize_choice(value, OBJECTIVES, "Objective")

    @field_validator("tone_style")
    @classmethod
    def validate_tone(cls, value: str | None) -> str | None:
        return _normalize_choice(value, TONE_STYLES, "Tone & style")

    @field_validator("email_length")
    @classmethod
    def validate_email_length(cls, value: str | None) -> str | None:
        return _normalize_choice(value, EMAIL_LENGTHS, "Email length")

    @field_validator("email_sending_mode")
    @classmethod
    def validate_sending_mode(cls, value: str | None) -> str | None:
        return _normalize_choice(value, SENDING_MODES, "Email sending mode")

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        result = _normalize_choice(value, STATUSES, "Status")
        assert result is not None
        return result


class CampaignUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = Field(None, max_length=4000)
    objective: str | None = Field(None, max_length=64)
    target_audience: str | None = Field(None, max_length=2000)
    product_service_context: str | None = Field(None, max_length=4000)
    value_proposition: str | None = Field(None, max_length=4000)
    system_prompt: str | None = Field(None, max_length=8000)
    tone_style: str | None = Field(None, max_length=64)
    personalization_instructions: str | None = Field(None, max_length=4000)
    research_instructions: str | None = Field(None, max_length=4000)
    restrictions: str | None = Field(None, max_length=4000)
    research_config: dict[str, Any] | None = None
    email_length: str | None = Field(None, max_length=32)
    call_to_action: str | None = Field(None, max_length=2000)
    email_sending_mode: str | None = Field(None, max_length=32)
    status: str | None = Field(None, max_length=32)

    @field_validator("name", "target_audience", "call_to_action")
    @classmethod
    def strip_single(cls, value: str | None) -> str | None:
        return _strip_single_line(value)

    @field_validator(
        "description",
        "product_service_context",
        "value_proposition",
        "system_prompt",
        "personalization_instructions",
        "research_instructions",
        "restrictions",
    )
    @classmethod
    def strip_multi(cls, value: str | None) -> str | None:
        return _strip_multiline(value)

    @field_validator("objective")
    @classmethod
    def validate_objective(cls, value: str | None) -> str | None:
        return _normalize_choice(value, OBJECTIVES, "Objective")

    @field_validator("tone_style")
    @classmethod
    def validate_tone(cls, value: str | None) -> str | None:
        return _normalize_choice(value, TONE_STYLES, "Tone & style")

    @field_validator("email_length")
    @classmethod
    def validate_email_length(cls, value: str | None) -> str | None:
        return _normalize_choice(value, EMAIL_LENGTHS, "Email length")

    @field_validator("email_sending_mode")
    @classmethod
    def validate_sending_mode(cls, value: str | None) -> str | None:
        return _normalize_choice(value, SENDING_MODES, "Email sending mode")

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str | None) -> str | None:
        return _normalize_choice(value, STATUSES, "Status")


class AddCampaignMemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    person_id: int = Field(..., ge=1)


class UpdateMemberEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email_subject: str = Field(..., min_length=1, max_length=500)
    email_body: str = Field(..., min_length=1, max_length=50000)

    @field_validator("email_subject")
    @classmethod
    def strip_subject(cls, value: str) -> str:
        cleaned = _strip_single_line(value)
        if not cleaned:
            raise ValueError("Email subject is required.")
        return cleaned

    @field_validator("email_body")
    @classmethod
    def strip_body(cls, value: str) -> str:
        cleaned = _strip_multiline(value)
        if not cleaned:
            raise ValueError("Email body is required.")
        return cleaned


class TriggerExecutionsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    member_ids: list[int] | None = None
    force: bool = False


class SendMemberEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: int | None = Field(None, ge=1)


class SendCampaignEmailsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    member_ids: list[int] | None = None
    account_id: int | None = Field(None, ge=1)
    force: bool = False


class CampaignOut(BaseModel):
    id: int
    name: str
    description: str | None
    objective: str | None = None
    target_audience: str | None = None
    product_service_context: str | None = None
    value_proposition: str | None = None
    system_prompt: str | None = None
    tone_style: str | None = None
    personalization_instructions: str | None = None
    research_instructions: str | None = None
    restrictions: str | None = None
    research_config: dict[str, Any] | None = None
    email_length: str | None = None
    call_to_action: str | None = None
    email_sending_mode: str | None = None
    config_version: int = 1
    status: str
    member_count: int
    created_at: datetime


class CampaignListOut(BaseModel):
    total: int
    items: list[CampaignOut]


class CampaignMemberOut(BaseModel):
    id: int
    full_name: str
    headline: str | None
    location: str | None
    email: str | None = None
    phone: str | None = None
    current_company: str | None
    source_count: int
    member_id: int
    email_subject: str | None = None
    email_body: str | None = None
    email_status: str = "pending"
    email_generated_at: datetime | None = None
    email_sent_at: datetime | None = None
    email_send_error: str | None = None
    latest_execution_id: str | None = None


class CampaignDetailOut(BaseModel):
    campaign: CampaignOut
    members: list[CampaignMemberOut]


class SendMemberResultOut(BaseModel):
    member_id: int
    person_id: int
    full_name: str
    status: str
    error: str | None = None
    email_status: str | None = None


class SendCampaignOut(BaseModel):
    campaign_id: int
    sent_count: int = 0
    failed_count: int = 0
    skipped_count: int = 0
    results: list[SendMemberResultOut] = Field(default_factory=list)
    message: str


class CampaignMemberResponse(BaseModel):
    member_id: int
    campaign_id: int
    person_id: int
    message: str


class GeneratedEmailOut(BaseModel):
    member_id: int
    person_id: int
    full_name: str
    email_subject: str
    email_body: str
    email_status: str
    email_generated_at: datetime | None = None
    execution_id: str | None = None


class CampaignExecutionOut(BaseModel):
    id: str
    campaign_id: int
    member_id: int
    person_id: int
    status: str
    config_version: int
    email_subject: str | None = None
    email_body: str | None = None
    personalization_rationale: str | None = None
    research_summary: str | None = None
    research_sources: list[Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    retryable: bool = False
    dispatch_attempts: int = 0
    n8n_execution_ref: str | None = None
    created_at: datetime
    dispatched_at: datetime | None = None
    completed_at: datetime | None = None


class ExecutionListOut(BaseModel):
    total: int
    items: list[CampaignExecutionOut]


class RunCampaignOut(BaseModel):
    campaign_id: int
    status: str
    queued_count: int = 0
    skipped_count: int = 0
    generated_count: int = 0
    failed_count: int = 0
    execution_ids: list[str] = Field(default_factory=list)
    results: list[GeneratedEmailOut] = Field(default_factory=list)
    message: str


class N8nCallbackRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    execution_id: str = Field(..., min_length=1, max_length=36)
    campaign_id: int | None = None
    member_id: int | None = None
    lead_id: int | None = None
    person_id: int | None = None
    status: str = Field(..., min_length=1, max_length=64)
    email_subject: str | None = Field(None, max_length=500)
    email_body: str | None = None
    personalization_rationale: str | None = None
    research_summary: str | None = None
    research_sources: list[Any] | None = None
    completed_at: str | None = None
    n8n_execution_ref: str | None = Field(None, max_length=255)
    error_code: str | None = Field(None, max_length=64)
    error_message: str | None = None
    retryable: bool | None = None
