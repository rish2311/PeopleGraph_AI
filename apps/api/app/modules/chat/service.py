import json
import re
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings, settings as default_settings
from app.modules.chat.providers import (
    ChatProvider,
    GeminiProvider,
    ProviderUnavailableError,
    get_provider,
)
from app.modules.chat.schemas import (
    ChatPersonOut,
    ChatResponse,
    ChatSourceOut,
    ChatToolOut,
    ChatTurn,
    WebSourceOut,
    GetPersonArgs,
    ListCompaniesArgs,
    SearchPeopleArgs,
    ToolCallIntent,
)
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
            has_fictional_data=False,
        )

    elif tool_name == "list_companies":
        company_rows = list_companies(db)
        tool_result = company_rows
        tool_payload_for_llm = {"total": len(company_rows), "companies": company_rows}

    else:
        raise InvalidToolCallError(f"Unknown tool: {tool_name}")

    has_fictional = any(p.get("is_fictional") for p in people_rows)

    # Nothing in the directory. Gemini may answer from Google Search. Ollama stays on the directory.
    if tool_name == "search_people" and tool_result["total"] == 0 and isinstance(active_provider, GeminiProvider):
        web_reply, web_pages = active_provider.search_web(
            WEB_SEARCH_PROMPT,
            _format_history(history or []) + f"Latest question: {message}",
        )
        return ChatResponse(
            reply=web_reply,
            people=[],
            sources=[],
            web_sources=[WebSourceOut(**page) for page in web_pages],
            tool=ChatToolOut(name=tool_name, arguments=tool_args),
            provider=active_provider.name,
            has_fictional_data=False,
        )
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
        has_fictional_data=has_fictional,
    )
