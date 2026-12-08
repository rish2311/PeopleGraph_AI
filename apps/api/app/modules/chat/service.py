import json
import re
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.modules.chat.providers import (
    ChatProvider,
    GeminiProvider,
    ProviderConfigError,
    ProviderUnavailableError,
    get_provider,
)
from app.modules.chat.schemas import (
    ChatPersonOut,
    ChatResponse,
    ChatSourceOut,
    ChatToolOut,
    ChatTurn,
    EnrichContactOut,
    ExternalPersonOut,
    WebSourceOut,
    GetPersonArgs,
    ListCompaniesArgs,
    SearchPeopleArgs,
    ToolCallIntent,
)
from app.modules.crustdata.client import (
    CrustdataClient,
    CrustdataCreditsError,
    CrustdataPermissionError,
    CrustdataRequestError,
    CrustdataUnavailableError,
    contact_from_enrich,
    people_from_search,
)
from app.modules.crustdata.filters import PersonLookup, filters_for_miss
from app.modules.chat.tools import (
    InvalidToolCallError,
    get_person,
    list_companies,
    search_people,
)

TOOL_SELECTION_SYSTEM_PROMPT = """You are a tool router for a local people directory database.
You must respond with ONLY a single JSON object selecting one of these tools:

1. {"tool": "respond", "arguments": {}}
   Use this for greetings, thanks, small talk, and questions about what you can do. Do not search the database for these.
2. {"tool": "search_people", "arguments": {"q": "<name, title, or location keywords, or empty string>", "company": "<company name or empty string>"}}
   Use this only when the user asks about people, roles, locations, employees at a company, or how many people are indexed.
3. {"tool": "list_companies", "arguments": {}}
   Use this when the user asks which companies are in the database.

Rules:
- Output ONLY valid JSON. No markdown, no explanation, no extra keys.
- Never write SQL.
- Never invent tool names or argument keys.
- Put company names in "company", and person names, job titles, or locations in "q".
- For "who is the CEO of Microsoft?", use company "Microsoft" and q "CEO". The same pattern applies to CTO, CFO, and COO.
- If the latest question refers back to earlier turns (for example "only the Bengaluru ones"), write ONE complete search that keeps the earlier constraints the user has not removed and adds the new one.
- Do not invent constraints the user never stated.
- For "how many people are indexed?", use {"tool": "search_people", "arguments": {"q": "", "company": ""}}.
- A greeting such as "hi" or "hello" is {"tool": "respond", "arguments": {}}. Never answer a greeting by listing people.
"""

GREETING_SYSTEM_PROMPT = """You are a friendly assistant for a people directory.
The user is greeting you or making small talk. Reply in one or two short sentences.
Match their tone: a greeting gets a greeting, thanks gets a short thanks.
You may invite them to ask about a person, role, or company.
Do not list people, companies, job titles, locations, or counts.
Do not invent names.
"""

_SMALL_TALK = {
    "hi",
    "hello",
    "hey",
    "hiya",
    "howdy",
    "yo",
    "hola",
    "hi there",
    "hello there",
    "hey there",
    "good morning",
    "good afternoon",
    "good evening",
    "thanks",
    "thank you",
    "thx",
    "how are you",
    "how's it going",
    "hows it going",
    "what's up",
    "whats up",
}


def is_small_talk(message: str) -> bool:
    text = re.sub(r"[!?.…,]+", "", message.strip().lower())
    text = re.sub(r"\s+", " ", text).strip()
    return text in _SMALL_TALK


_GREETING_FALLBACK = "Hi. Ask me about a person, a role, or a company in this directory."

WEB_SEARCH_PROMPT = """The person is not in the local directory. Answer using Google Search.
Use the earlier conversation to resolve words like "his", "her", or "their number".
Search for the public details the user asked about: name, role, company, office address, and any phone or email printed on a public page.
A published company phone or contact email counts. Say so if that is a company number rather than a personal mobile.
Do not invent a phone number or email. If no page prints one, say that the public pages do not list it.
If more than one company matches the name, name the company the pages refer to.
"""

LOOKUP_SYSTEM_PROMPT = """You extract a people-search lookup for an external dataset.
Return ONLY a JSON object with these keys: "name", "company", "title", "country", "city".
Use empty strings for unknown values. Do not add keys.

Rules:
- Person names go in "name". Company names go in "company". Job titles go in "title".
- Put a city in "city" and a country in "country". Use the full country name, such as "India" or "United States".
- For CEO, CTO, CFO, and COO, put the full title in "title": Chief Executive Officer, Chief Technology Officer, Chief Financial Officer, or Chief Operating Officer.
- For follow-ups like "what is his email?" or "can I get her number?", copy the person name and company from the earlier conversation into "name" and "company".
- If the user is asking how many people are indexed, or which companies are in the local database, return all empty strings.
- Do not invent a company, title, city, or country the user did not ask about.
"""

CRUSTDATA_REPLY_PROMPT = """You are a grounded assistant.
The local directory has no matching records. The JSON below is from Crustdata, an external people dataset. These people are not in this database.

Strict rules:
- Name ONLY people present in the Crustdata result. Never invent a person.
- Say that the people are from Crustdata and are not in this database.
- Use only the name, title, headline, location, email, and phone in the result.
- Prefer the person whose title or headline best matches the asked role. For a CEO question, prefer someone whose title or headline includes CEO, Founder, or Chief Executive.
- If an email or phone is present and the user asked for contact details, state that exact value. Never invent an email or phone.
- If the user asked for an email or phone and the result has "contact_checked": true but no email and no phone, say clearly that Crustdata did not find an email or phone number for that person.
- Do not invent an email, phone, headcount, seniority, or employer that is not written in the result.
- Do not use markdown bold or links.
- If the result lists no people, say Crustdata returned no matching people. Do not suggest that such people do not exist.
"""

_CONTACT_REQUEST_RE = re.compile(
    r"\b(email|e[\s-]?mail|phone|mobile|contact(?:\s+details)?|phone\s+number|number)\b",
    re.IGNORECASE,
)

REPLY_SYSTEM_PROMPT = """You are a grounded assistant for a local people directory.
Write a concise answer using ONLY the database tool result provided below.

Strict rules:
- Name ONLY people present in the tool result. Never invent or guess any person.
- For "how many" questions, use the exact "total" number from the tool result.
- If any record has "is_fictional": true, explicitly state that the record is fictional.
- If the tool result includes an email or phone, state that exact value when the user asks for contact details. Never invent an email or phone that is not in the result.
- Do not invent seniority, skills, education, or employment dates.
- If information is missing from the tool result, say it is not recorded.
"""

_CAP_PAIR_RE = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b")
_SAFE_CAPITALIZED_PREFIXES = {
    "Note",
    "Total",
    "PeopleGraph",
    "Example",
    "Currently",
    "Based",
    "According",
    "Here",
    "There",
    "The",
    "This",
    "No",
    "Yes",
    "Source",
    "Sources",
    "Company",
    "Companies",
    "Database",
    "Directory",
    "Fictional",
}


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _parse_json_with_retry(
    provider: ChatProvider,
    system_prompt: str,
    user_prompt: str,
) -> dict[str, Any]:
    raw = provider.generate_json(system_prompt, user_prompt)
    for attempt in range(2):
        try:
            parsed = json.loads(_strip_json_fences(raw))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
        if attempt == 0:
            raw = provider.generate_json(
                system_prompt,
                (
                    f"Your previous output was not a valid JSON object. "
                    f"Return ONLY valid JSON for this user question: {user_prompt}"
                ),
            )
    raise ProviderUnavailableError(
        f"Selected provider '{provider.name}' returned unusable JSON after retry."
    )


def _validate_tool_call(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    try:
        intent = ToolCallIntent.model_validate(payload)
    except ValidationError as exc:
        raise InvalidToolCallError(f"Invalid tool call: {exc}") from exc

    try:
        if intent.tool == "search_people":
            validated = SearchPeopleArgs.model_validate(intent.arguments)
            return intent.tool, validated.model_dump()
        if intent.tool == "get_person":
            validated = GetPersonArgs.model_validate(intent.arguments)
            return intent.tool, validated.model_dump()
        if intent.tool == "list_companies":
            ListCompaniesArgs.model_validate(intent.arguments)
            return intent.tool, {}
        if intent.tool == "respond":
            ListCompaniesArgs.model_validate(intent.arguments)
            return intent.tool, {}
    except ValidationError as exc:
        raise InvalidToolCallError(f"Invalid arguments for {intent.tool}: {exc}") from exc

    raise InvalidToolCallError(f"Unsupported tool: {intent.tool}")


def is_reply_grounded(
    reply: str,
    people: list[dict[str, Any]],
    companies: list[dict[str, Any]],
) -> bool:
    """Return False if the reply appears to name a person absent from the tool result."""
    allowed_blob_parts: list[str] = []
    for p in people:
        for key in ("full_name", "headline", "location", "email", "phone", "current_company", "summary"):
            val = p.get(key)
            if isinstance(val, str):
                allowed_blob_parts.append(val)
    for c in companies:
        for key in ("name", "domain", "industry"):
            val = c.get(key)
            if isinstance(val, str):
                allowed_blob_parts.append(val)
    allowed_blob = " | ".join(allowed_blob_parts).lower()

    for match in _CAP_PAIR_RE.finditer(reply):
        phrase = match.group(1)
        words = phrase.split()
        # Strip leading sentence-starter word if it's a common boilerplate word
        if len(words) >= 2 and words[0] in _SAFE_CAPITALIZED_PREFIXES:
            remainder = " ".join(words[1:])
            if len(words) == 2 and remainder.lower() in allowed_blob:
                continue
            if len(words) > 2 and remainder.lower() in allowed_blob:
                continue
        if phrase.lower() in allowed_blob:
            continue
        return False
    return True


def _build_fallback_reply(
    tool_name: str,
    tool_result: dict[str, Any] | list[dict[str, Any]],
    has_fictional: bool,
) -> str:
    if tool_name == "list_companies":
        assert isinstance(tool_result, list)
        if not tool_result:
            return "No indexed companies were found in the database."
        names = ", ".join(c["name"] for c in tool_result)
        return f"Indexed companies ({len(tool_result)}): {names}."

    assert isinstance(tool_result, dict)
    total = tool_result.get("total", 0)
    items = tool_result.get("items", [])
    if total == 0 or not items:
        return (
            "No indexed people match your query. "
            "This means there are no matching records in this database, "
            "not that such employees do not exist."
        )

    lines = []
    for p in items:
        role = p.get("headline") or "Role not available"
        company = p.get("current_company") or "Employer unverified"
        location = p.get("location") or "Location unavailable"
        tag = " [fictional]" if p.get("is_fictional") else ""
        contact = ", ".join(part for part in (p.get("email"), p.get("phone")) if part)
        contact_text = f"; {contact}" if contact else ""
        lines.append(f"{p['full_name']} — {role} at {company} ({location}){contact_text}{tag}")

    summary = f"Found {total} indexed record(s): " + "; ".join(lines) + "."
    if has_fictional:
        summary += " Note: fictional demo records are not real professionals."
    return summary


MAX_HISTORY_TURNS = 6
MAX_HISTORY_CHARS = 500


def _format_history(history: list[ChatTurn]) -> str:
    recent = history[-MAX_HISTORY_TURNS:]
    if not recent:
        return ""
    lines = [f"{turn.role}: {turn.content[:MAX_HISTORY_CHARS]}" for turn in recent]
    return (
        "Earlier conversation, for resolving follow-up questions only:\n"
        + "\n".join(lines)
        + "\n\n"
    )


def _lookup_people(provider: ChatProvider, message: str, history: list[ChatTurn], tool_args: dict[str, Any]) -> PersonLookup:
    prompt = (
        _format_history(history)
        + f"Latest question: {message}\n"
        + f"Router hint: q={tool_args.get('q', '')!r}, company={tool_args.get('company', '')!r}."
    )
    try:
        raw = _parse_json_with_retry(provider, LOOKUP_SYSTEM_PROMPT, prompt)
        return PersonLookup.model_validate(raw)
    except (ProviderUnavailableError, ValidationError):
        return PersonLookup()


def _crustdata_reply(
    provider: ChatProvider,
    message: str,
    external_rows: list[dict[str, Any]],
    company_hint: str = "",
    contact_requested: bool = False,
) -> str:
    if contact_requested and len(external_rows) == 1:
        missing = _contact_not_found_message(external_rows[0], message)
        if missing is not None:
            return missing

    grounded_rows = [
        {
            "full_name": row["full_name"],
            "headline": row.get("headline") or row.get("current_title"),
            "location": row.get("location"),
            "current_company": company_hint or None,
            "summary": row.get("current_title"),
            "email": row.get("email"),
            "phone": row.get("phone"),
        }
        for row in external_rows
    ]
    payload = {"total": len(external_rows), "people": external_rows, "source": "crustdata"}
    candidate = provider.generate_text(
        CRUSTDATA_REPLY_PROMPT,
        f"User question: {message}\n\nCrustdata result JSON:\n{json.dumps(payload, ensure_ascii=False)}",
    )
    if is_reply_grounded(candidate, grounded_rows, [{"name": company_hint}] if company_hint else []):
        if contact_requested and not _reply_mentions_missing_contact(candidate, external_rows):
            missing = _contact_not_found_message(external_rows[0], message) if len(external_rows) == 1 else None
            if missing is not None:
                return missing
        return candidate
    preferred = _preferred_leader(external_rows, message)
    if preferred is not None:
        missing = _contact_not_found_message(preferred, message) if contact_requested else None
        return missing or _format_external_person(preferred)
    lines = [_format_external_person(row, note=False) for row in external_rows]
    return (
        "Crustdata returned these people. They are not in this database: "
        + "; ".join(lines)
        + "."
    )


def _reply_mentions_missing_contact(reply: str, rows: list[dict[str, Any]]) -> bool:
    if any(row.get("email") or row.get("phone") for row in rows):
        return True
    text = reply.lower()
    return "not find" in text or "not found" in text or "no email" in text or "no phone" in text


def _contact_not_found_message(row: dict[str, Any], message: str) -> str | None:
    if not row.get("contact_checked"):
        return None
    if row.get("email") or row.get("phone"):
        return None
    name = row.get("full_name") or "this person"
    text = message.lower()
    want_email = bool(re.search(r"\be[\s-]?mail\b", text))
    want_phone = bool(re.search(r"\b(phone|mobile|number)\b", text))
    if want_email and not want_phone:
        return f"Crustdata did not find an email for {name}."
    if want_phone and not want_email:
        return f"Crustdata did not find a phone number for {name}."
    return f"Crustdata did not find an email or phone number for {name}."


def _format_external_person(row: dict[str, Any], note: bool = True) -> str:
    role = row.get("current_title") or row.get("headline") or "Title not available"
    location = row.get("location") or "Location unavailable"
    parts = [f"{row['full_name']} — {role} ({location})"]
    contact = ", ".join(part for part in (row.get("email"), row.get("phone")) if part)
    if contact:
        parts.append(contact)
    text = "; ".join(parts) + "."
    if note:
        text += " This profile is from Crustdata and is not in this database."
    return text


def _preferred_leader(rows: list[dict[str, Any]], message: str) -> dict[str, Any] | None:
    """Pick the best matching leader when the model reply fails grounding."""
    text = message.lower()
    ranked: list[tuple[int, dict[str, Any]]] = []
    for row in rows:
        blob = " ".join(
            part.lower()
            for part in (row.get("full_name"), row.get("current_title"), row.get("headline"))
            if isinstance(part, str)
        )
        score = 0
        if "ceo" in text or "chief executive" in text:
            if "ceo" in blob or "chief executive" in blob:
                score += 3
            if "founder" in blob:
                score += 2
        if "cto" in text or "chief technology" in text:
            if "cto" in blob or "chief technology" in blob:
                score += 3
        if "cfo" in text or "chief financial" in text:
            if "cfo" in blob or "chief financial" in blob:
                score += 3
        if "coo" in text or "chief operating" in text:
            if "coo" in blob or "chief operating" in blob:
                score += 3
        if score:
            ranked.append((score, row))
    if not ranked:
        return rows[0] if rows else None
    ranked.sort(key=lambda item: item[0], reverse=True)
    return ranked[0][1]


def _web_search_response(
    provider: GeminiProvider,
    message: str,
    history: list[ChatTurn],
    tool_name: str,
    tool_args: dict[str, Any],
) -> ChatResponse:
    web_reply, web_pages = provider.search_web(
        WEB_SEARCH_PROMPT,
        _format_history(history) + f"Latest question: {message}",
    )
    return ChatResponse(
        reply=web_reply,
        people=[],
        sources=[],
        web_sources=[WebSourceOut(**page) for page in web_pages],
        tool=ChatToolOut(name=tool_name, arguments=tool_args),
        provider=provider.name,
        data_origin="gemini",
        has_fictional_data=False,
    )


def wants_contact_details(message: str) -> bool:
    return bool(_CONTACT_REQUEST_RE.search(message))


def _contact_fields_for_message(message: str) -> list[str]:
    text = message.lower()
    fields = ["contact.business_emails"]
    if re.search(r"\b(phone|mobile|number|contact(?:\s+details)?)\b", text):
        fields.append("contact.phone_numbers")
    return fields


def _search_crustdata(
    client: CrustdataClient,
    filters: dict[str, Any],
) -> list[dict[str, Any]]:
    payload = client.search_people(filters)
    return people_from_search(payload)


def _enrich_one_person(
    client: CrustdataClient,
    person: dict[str, Any],
    fields: list[str],
) -> dict[str, Any]:
    person_id = person.get("crustdata_person_id")
    profile_url = person.get("profile_url")
    enriched = dict(person)
    enriched["contact_checked"] = True
    if isinstance(person_id, int):
        payload = client.enrich_contact(person_ids=[person_id], fields=fields)
    elif isinstance(profile_url, str) and profile_url:
        payload = client.enrich_contact(profile_urls=[profile_url], fields=fields)
    else:
        return enriched

    contact = contact_from_enrich(payload)
    if contact.get("email"):
        enriched["email"] = contact["email"]
        enriched["email_status"] = contact.get("email_status")
    if contact.get("phone"):
        enriched["phone"] = contact["phone"]
    if contact.get("crustdata_person_id") and not enriched.get("crustdata_person_id"):
        enriched["crustdata_person_id"] = contact["crustdata_person_id"]
    return enriched


def enrich_external_contact(
    *,
    crustdata_person_id: int | None = None,
    profile_url: str | None = None,
    cfg: Settings = default_settings,
) -> EnrichContactOut:
    """Call Crustdata contact enrich for one person. Email only — costs credits."""
    if not cfg.crustdata_api_key.strip():
        raise ProviderConfigError("Crustdata is not configured.")
    if crustdata_person_id is None and not (profile_url or "").strip():
        raise InvalidToolCallError("Provide crustdata_person_id or profile_url.")

    client = CrustdataClient(
        api_key=cfg.crustdata_api_key.strip(),
        base_url=cfg.crustdata_base_url,
        api_version=cfg.crustdata_api_version,
        timeout=cfg.chat_timeout_seconds,
    )
    person: dict[str, Any] = {
        "crustdata_person_id": crustdata_person_id,
        "profile_url": (profile_url or "").strip() or None,
    }
    enriched = _enrich_one_person(client, person, ["contact.business_emails"])
    return EnrichContactOut(
        crustdata_person_id=enriched.get("crustdata_person_id") or crustdata_person_id,
        email=enriched.get("email"),
        email_status=enriched.get("email_status"),
        phone=enriched.get("phone"),
    )


def _pick_person_for_contact(rows: list[dict[str, Any]], message: str, lookup_name: str) -> dict[str, Any] | None:
    if not rows:
        return None
    name = lookup_name.strip().lower()
    if name:
        for row in rows:
            full_name = str(row.get("full_name") or "").lower()
            if name in full_name or full_name in name:
                return row
    return _preferred_leader(rows, message) or rows[0]


def _crustdata_miss_response(
    provider: GeminiProvider,
    message: str,
    history: list[ChatTurn],
    tool_name: str,
    tool_args: dict[str, Any],
    cfg: Settings,
) -> ChatResponse | None:
    """Search Crustdata after a local miss. None means the caller should use Google Search.

    Order is fixed: Crustdata first, Google Search only if this returns None.
    """
    if not cfg.crustdata_api_key.strip():
        return None

    lookup = _lookup_people(provider, message, history, tool_args)
    filters = filters_for_miss(lookup, tool_args.get("q", ""), tool_args.get("company", ""))
    if filters is None:
        return None

    client = CrustdataClient(
        api_key=cfg.crustdata_api_key.strip(),
        base_url=cfg.crustdata_base_url,
        api_version=cfg.crustdata_api_version,
        timeout=cfg.chat_timeout_seconds,
    )
    contact_requested = wants_contact_details(message)
    try:
        external_rows = _search_crustdata(client, filters)
        if contact_requested and external_rows:
            chosen = _pick_person_for_contact(external_rows, message, lookup.name)
            if chosen is not None:
                chosen = _enrich_one_person(
                    client,
                    chosen,
                    _contact_fields_for_message(message),
                )
                external_rows = [chosen]
    except (CrustdataCreditsError, CrustdataPermissionError) as exc:
        return ChatResponse(
            reply=f"Crustdata could not search: {exc}",
            people=[],
            sources=[],
            tool=ChatToolOut(name=tool_name, arguments=tool_args),
            provider=provider.name,
            data_origin="crustdata",
            has_fictional_data=False,
        )
    except CrustdataRequestError:
        return None
    except CrustdataUnavailableError as exc:
        raise ProviderUnavailableError(str(exc)) from exc

    if not external_rows:
        return None

    company_hint = (lookup.company or tool_args.get("company", "")).strip()
    # contact_checked is only used to build the reply; ExternalPersonOut ignores unknown keys.
    reply_rows = external_rows
    return ChatResponse(
        reply=_crustdata_reply(
            provider,
            message,
            reply_rows,
            company_hint=company_hint,
            contact_requested=contact_requested,
        ),
        people=[],
        sources=[],
        external_people=[
            ExternalPersonOut(**{k: v for k, v in row.items() if k != "contact_checked"})
            for row in external_rows
        ],
        tool=ChatToolOut(name=tool_name, arguments=tool_args),
        provider=provider.name,
        data_origin="crustdata",
        has_fictional_data=False,
    )


def run_chat(
    db: Session,
    message: str,
    cfg: Settings = default_settings,
    provider: ChatProvider | None = None,
    history: list[ChatTurn] | None = None,
) -> ChatResponse:
    active_provider = provider or get_provider(cfg)

    if is_small_talk(message):
        candidate = active_provider.generate_text(GREETING_SYSTEM_PROMPT, message)
        reply = candidate if is_reply_grounded(candidate, [], []) else _GREETING_FALLBACK
        return ChatResponse(
            reply=reply,
            people=[],
            sources=[],
            tool=ChatToolOut(name="respond", arguments={}),
            provider=active_provider.name,
            data_origin=active_provider.name,
            has_fictional_data=False,
        )

    # History is used only to pick the search. Names in the reply still come from the new tool result.
    routing_prompt = _format_history(history or []) + f"Latest question: {message}"
    raw_intent = _parse_json_with_retry(
        active_provider,
        TOOL_SELECTION_SYSTEM_PROMPT,
        routing_prompt,
    )
    tool_name, tool_args = _validate_tool_call(raw_intent)

    allowed_person_ids: set[int] = set()
    people_rows: list[dict[str, Any]] = []
    company_rows: list[dict[str, Any]] = []
    sources_out: list[ChatSourceOut] = []

    if tool_name == "search_people":
        tool_result = search_people(
            db,
            q=tool_args.get("q", ""),
            company=tool_args.get("company", ""),
        )
        people_rows = tool_result["items"]
        allowed_person_ids = {p["id"] for p in people_rows}

        # Fetch detail/sources via get_person for small result sets so sources & fictional flags are complete
        enriched_details = []
        if 1 <= len(people_rows) <= 5:
            for person_row in people_rows:
                detail = get_person(db, person_row["id"], allowed_person_ids)
                enriched_details.append(detail)
                for src in detail["sources"]:
                    sources_out.append(ChatSourceOut(**src))
            tool_payload_for_llm: dict[str, Any] = {
                "total": tool_result["total"],
                "people": enriched_details,
            }
        else:
            tool_payload_for_llm = tool_result

    elif tool_name == "get_person":
        # Enforces the Phase 0 rule: person_id must come from search_people in this request
        get_person(db, tool_args["person_id"], allowed_person_ids)
        raise InvalidToolCallError("get_person requires a prior search_people result.")

    elif tool_name == "respond":
        candidate = active_provider.generate_text(GREETING_SYSTEM_PROMPT, message)
        reply = candidate if is_reply_grounded(candidate, [], []) else _GREETING_FALLBACK
        return ChatResponse(
            reply=reply,
            people=[],
            sources=[],
            tool=ChatToolOut(name="respond", arguments={}),
            provider=active_provider.name,
            data_origin=active_provider.name,
            has_fictional_data=False,
        )

    elif tool_name == "list_companies":
        company_rows = list_companies(db)
        tool_result = company_rows
        tool_payload_for_llm = {"total": len(company_rows), "companies": company_rows}

    else:
        raise InvalidToolCallError(f"Unknown tool: {tool_name}")

    has_fictional = any(p.get("is_fictional") for p in people_rows)

    # Nothing in the directory. Gemini asks Crustdata, then Google Search. Ollama stays on the directory.
    if tool_name == "search_people" and tool_result["total"] == 0 and isinstance(active_provider, GeminiProvider):
        crustdata_response = _crustdata_miss_response(
            active_provider,
            message,
            history or [],
            tool_name,
            tool_args,
            cfg,
        )
        if crustdata_response is not None:
            return crustdata_response
        return _web_search_response(active_provider, message, history or [], tool_name, tool_args)
    if tool_name == "search_people" and tool_result["total"] == 0:
        reply = _build_fallback_reply(tool_name, tool_result, has_fictional=False)
    elif tool_name == "list_companies" and not company_rows:
        reply = _build_fallback_reply(tool_name, company_rows, has_fictional=False)
    else:
        llm_prompt = (
            f"User question: {message}\n\n"
            f"Tool executed: {tool_name}\n"
            f"Tool result JSON:\n{json.dumps(tool_payload_for_llm, ensure_ascii=False)}"
        )
        candidate_reply = active_provider.generate_text(REPLY_SYSTEM_PROMPT, llm_prompt)
        if not is_reply_grounded(candidate_reply, people_rows, company_rows):
            reply = _build_fallback_reply(tool_name, tool_result, has_fictional=has_fictional)
        else:
            reply = candidate_reply
            if has_fictional and "fictional" not in reply.lower():
                reply += " (Note: this record is from the fictional demo seed.)"

    return ChatResponse(
        reply=reply,
        people=[ChatPersonOut(**p) for p in people_rows],
        sources=sources_out,
        tool=ChatToolOut(name=tool_name, arguments=tool_args),
        provider=active_provider.name,
        data_origin="directory",
        has_fictional_data=has_fictional,
    )
