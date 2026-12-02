from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class ExternalPersonOut(BaseModel):
    """A person returned by Crustdata. Not a row in the local index."""

    crustdata_person_id: int | None = None
    full_name: str
    headline: str | None = None
    current_title: str | None = None
    location: str | None = None
    profile_url: str | None = None
    email: str | None = None
    email_status: str | None = None
    phone: str | None = None
    source: Literal["crustdata"] = "crustdata"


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
    has_fictional_data: bool = False
