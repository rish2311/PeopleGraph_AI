from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.modules.crustdata.filters import PersonLookup


class CrustdataSearchRequest(PersonLookup):
    """Filter-based Person Search. At least one filter is required."""

    limit: int = Field(default=25, ge=1, le=50)

    @model_validator(mode="after")
    def require_one_filter(self) -> "CrustdataSearchRequest":
        if not any(
            (
                self.name.strip(),
                self.company.strip(),
                self.title.strip(),
                self.country.strip(),
                self.city.strip(),
            )
        ):
            raise ValueError("Provide at least one of name, company, title, country, or city.")
        return self


class CrustdataRoleOut(BaseModel):
    company: str | None = None
    title: str | None = None


class CrustdataEducationOut(BaseModel):
    school: str | None = None
    degree: str | None = None


class CrustdataPersonOut(BaseModel):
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
    current_roles: list[CrustdataRoleOut] = Field(default_factory=list)
    past_roles: list[CrustdataRoleOut] = Field(default_factory=list)
    education: list[CrustdataEducationOut] = Field(default_factory=list)
    profile_url: str | None = None
    email: str | None = None
    email_status: str | None = None
    phone: str | None = None
    source: Literal["crustdata"] = "crustdata"


class CrustdataSearchOut(BaseModel):
    total: int
    items: list[CrustdataPersonOut]
