from pydantic import BaseModel, ConfigDict, Field

_TITLE_FIELD = "experience.employment_details.current.title"
_HEADLINE_FIELD = "basic_profile.headline"
_SENIORITY_FIELD = "experience.employment_details.current.seniority_level"

# Crustdata often stores "Founder" as the title while "CEO" only appears in the headline.
# Closed seniority values: CXO and Owner / Partner. "CEO" and "Founder" are not seniority levels.
_LEADERSHIP = {
    # Title is often "Founder" while "CEO" lives only in the headline.
    "ceo": {
        "titles": ("Chief Executive Officer", "CEO", "Founder", "Co-Founder", "Co Founder"),
        "headlines": ("CEO", "Chief Executive Officer"),
        "seniority": (),
    },
    "chief executive officer": {
        "titles": ("Chief Executive Officer", "CEO", "Founder", "Co-Founder", "Co Founder"),
        "headlines": ("CEO", "Chief Executive Officer"),
        "seniority": (),
    },
    "cto": {
        "titles": ("Chief Technology Officer", "CTO"),
        "headlines": ("CTO", "Chief Technology Officer"),
        "seniority": (),
    },
    "chief technology officer": {
        "titles": ("Chief Technology Officer", "CTO"),
        "headlines": ("CTO", "Chief Technology Officer"),
        "seniority": (),
    },
    "cfo": {
        "titles": ("Chief Financial Officer", "CFO"),
        "headlines": ("CFO", "Chief Financial Officer"),
        "seniority": (),
    },
    "chief financial officer": {
        "titles": ("Chief Financial Officer", "CFO"),
        "headlines": ("CFO", "Chief Financial Officer"),
        "seniority": (),
    },
    "coo": {
        "titles": ("Chief Operating Officer", "COO"),
        "headlines": ("COO", "Chief Operating Officer"),
        "seniority": (),
    },
    "chief operating officer": {
        "titles": ("Chief Operating Officer", "COO"),
        "headlines": ("COO", "Chief Operating Officer"),
        "seniority": (),
    },
}


class PersonLookup(BaseModel):
    """Slots the model may fill. Field names here are ours, not Crustdata's."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(default="", max_length=120)
    company: str = Field(default="", max_length=120)
    title: str = Field(default="", max_length=120)
    country: str = Field(default="", max_length=120)
    city: str = Field(default="", max_length=120)


def filters_for_miss(lookup: PersonLookup, tool_q: str, tool_company: str) -> dict | None:
    """Map a lookup onto Person Search filters.

    Company names use `(.)` because `=` matches the whole stored string.
    Titles use `[.]` because `=` and `in` match the entire title.
    Country uses `=` with the full country name. `(.)` is unsafe there:
    "Austria" also matches Australia.
    """
    company = lookup.company.strip() or tool_company.strip()
    title = lookup.title.strip()
    if not title and tool_q.strip().lower() in _LEADERSHIP:
        title = tool_q.strip()
    name = lookup.name.strip()
    country = lookup.country.strip()
    city = lookup.city.strip()

    conditions: list[dict] = []
    if name:
        conditions.append({"field": "basic_profile.name", "type": "(.)", "value": name})
    if company:
        conditions.append(
            {
                "field": "experience.employment_details.current.company_name",
                "type": "(.)",
                "value": company,
            }
        )
    title_filter = _title_filter(title)
    if title_filter is not None:
        conditions.append(title_filter)
    if country:
        conditions.append({"field": "basic_profile.location.country", "type": "=", "value": country})
    if city:
        conditions.append({"field": "basic_profile.location.city", "type": "=", "value": city})

    if not conditions:
        return None
    if len(conditions) == 1:
        return conditions[0]
    return {"op": "and", "conditions": conditions}


def _title_filter(title: str) -> dict | None:
    cleaned = title.strip()
    if not cleaned:
        return None
    leadership = _LEADERSHIP.get(cleaned.lower())
    if leadership is None:
        return {"field": _TITLE_FIELD, "type": "[.]", "value": cleaned}

    leaves: list[dict] = []
    for phrase in leadership["titles"]:
        leaves.append({"field": _TITLE_FIELD, "type": "[.]", "value": phrase})
    for phrase in leadership["headlines"]:
        leaves.append({"field": _HEADLINE_FIELD, "type": "[.]", "value": phrase})
    for value in leadership["seniority"]:
        leaves.append({"field": _SENIORITY_FIELD, "type": "=", "value": value})
    if len(leaves) == 1:
        return leaves[0]
    return {"op": "or", "conditions": leaves}
