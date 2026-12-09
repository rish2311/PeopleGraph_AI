from app.core.config import Settings
from app.modules.chat.providers import ProviderConfigError
from app.modules.crustdata.client import DETAIL_SEARCH_FIELDS, CrustdataClient, people_from_search
from app.modules.crustdata.filters import PersonLookup, filters_for_miss
from app.modules.crustdata.schemas import CrustdataPersonOut, CrustdataSearchOut, CrustdataSearchRequest


def search_external_people(payload: CrustdataSearchRequest, cfg: Settings) -> CrustdataSearchOut:
    if not cfg.crustdata_api_key.strip():
        raise ProviderConfigError("Crustdata is not configured.")

    lookup = PersonLookup(
        name=payload.name,
        company=payload.company,
        title=payload.title,
        country=payload.country,
        city=payload.city,
    )
    filters = filters_for_miss(lookup, tool_q="", tool_company="")
    if filters is None:
        # Request validator already requires at least one filter.
        return CrustdataSearchOut(total=0, items=[])

    client = CrustdataClient(
        api_key=cfg.crustdata_api_key.strip(),
        base_url=cfg.crustdata_base_url,
        api_version=cfg.crustdata_api_version,
        timeout=cfg.chat_timeout_seconds,
    )
    raw = client.search_people(filters, limit=payload.limit, fields=DETAIL_SEARCH_FIELDS)
    people = people_from_search(raw)
    total = raw.get("total_count")
    if not isinstance(total, int) or total < 0:
        total = len(people)

    items = [CrustdataPersonOut.model_validate(row) for row in people]
    return CrustdataSearchOut(total=total, items=items)
