from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)
    # Recent conversation sent by the browser. The server stores nothing between requests.
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)

    @field_validator("message")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message must not be empty.")
        return cleaned


class SearchPeopleArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: str = Field("", max_length=120)
    company: str = Field("", max_length=120)


class GetPersonArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    person_id: int = Field(..., ge=1)


class ListCompaniesArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolCallIntent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: Literal["search_people", "get_person", "list_companies", "respond"]
    arguments: dict[str, Any] = Field(default_factory=dict)


class ChatPersonOut(BaseModel):
    id: int
    full_name: str
    headline: str | None
    location: str | None
    email: str | None = None
    phone: str | None = None
    current_company: str | None
    source_count: int
    is_fictional: bool = False


class ChatSourceOut(BaseModel):
    person_id: int
    type: str
    reference: str


class WebSourceOut(BaseModel):
    title: str
    url: str


class ExternalRoleOut(BaseModel):
    company: str | None = None
    title: str | None = None


class ExternalEducationOut(BaseModel):
    school: str | None = None
    degree: str | None = None


class ExternalPersonOut(BaseModel):
    """A person returned by Crustdata. Not a row in the local index."""

    model_config = ConfigDict(extra="ignore")

    crustdata_person_id: int | None = None
    full_name: str
    headline: str | None = None
    current_title: str | None = None
    current_company: str | None = None
    summary: str | None = None
    location: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    languages: list[str] = Field(default_factory=list)
    current_roles: list[ExternalRoleOut] = Field(default_factory=list)
    past_roles: list[ExternalRoleOut] = Field(default_factory=list)
    education: list[ExternalEducationOut] = Field(default_factory=list)
    profile_url: str | None = None
    email: str | None = None
    email_status: str | None = None
    phone: str | None = None
    source: Literal["crustdata", "gemini"] = "crustdata"


class EnrichContactRequest(BaseModel):
    crustdata_person_id: int | None = Field(default=None, ge=1)
    profile_url: str | None = Field(default=None, max_length=500)

    @field_validator("profile_url")
    @classmethod
    def strip_profile_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def require_person_or_url(self) -> "EnrichContactRequest":
        if self.crustdata_person_id is None and not self.profile_url:
            raise ValueError("Provide crustdata_person_id or profile_url.")
        return self


class EnrichContactOut(BaseModel):
    crustdata_person_id: int | None = None
    email: str | None = None
    email_status: str | None = None
    phone: str | None = None


class ChatToolOut(BaseModel):
    name: Literal["search_people", "get_person", "list_companies", "respond"]
    arguments: dict[str, Any]


class ChatResponse(BaseModel):
    reply: str
    people: list[ChatPersonOut]
    sources: list[ChatSourceOut]
    web_sources: list[WebSourceOut] = Field(default_factory=list)
    external_people: list[ExternalPersonOut] = Field(default_factory=list)
    tool: ChatToolOut
    provider: Literal["ollama", "gemini"]
    # Where the answer content came from (not just which LLM phrased it).
    data_origin: Literal["directory", "crustdata", "gemini", "ollama"]
    has_fictional_data: bool = False
