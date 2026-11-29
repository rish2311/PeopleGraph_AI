PHASE 0 — CHATBOT OVER THE LOCAL DATABASE

Estimated duration: a few days, before Phase 1

Primary objective: Ship a local chat interface that answers questions by reading people and companies already stored in PostgreSQL.

Phase completion milestone: A user can ask a plain-language question and receive an answer built only from database rows, or a clear statement that the directory has no match.

This is the first usable product. It is separate from the source-validation gate in plan.md. Phase 0 may run entirely on the fictional demo seed. Real professional records still wait for the Phase 1 source allowlist.

The starter already exposes people search, person detail, and company list. Phase 0 wraps those lookups in a chat tool layer. It does not add ingestion, embeddings, or live discovery.

0.1 Model runtime

Choose the chat model with one environment variable. The app calls only that provider. Both providers use the same database tools and the same answer rules.

CHAT_PROVIDER=ollama

Default. Ollama on the same machine as the app. No API key. Use one small quantized instruction model that can return either a tool call or a short JSON intent. Pick the smallest model that reliably chooses the correct lookup on the Phase 0 examples below.

CHAT_PROVIDER=gemini

Gemini on its free tier. Requires a Gemini API key in the environment. If CHAT_PROVIDER is gemini and the key is missing, chat fails at startup or on the first request with a clear configuration error.

Any other value is a configuration error. The app does not switch providers when the selected one is down, times out, or returns unusable JSON.

If native tool calling is unreliable on the selected model, accept a constrained JSON intent and let the backend execute the lookup. The model does not write SQL.

Configuration:

CHAT_PROVIDER, ollama or gemini. Default ollama.

Ollama base URL, defaulting to the local daemon. Used only when CHAT_PROVIDER=ollama.

Local model name, set by environment variable. Used only when CHAT_PROVIDER=ollama.

Gemini model name, set by environment variable. Used only when CHAT_PROVIDER=gemini.

Gemini API key, required only when CHAT_PROVIDER=gemini.

Request timeout and a single retry on malformed JSON.

Acceptance criteria: with the database up and the selected model stopped, the existing people search page still works. With CHAT_PROVIDER=ollama, the chat endpoint answers through Ollama and does not call Gemini. With CHAT_PROVIDER=gemini and a Gemini key set, the same question answers through Gemini and does not call Ollama. The response names the provider that was selected.

0.2 Fixed database tools

Expose three tools. Each one calls the existing API behavior. Parameters are validated by the backend.

search_people

Inputs: q (name, title, or location text), company (optional).

Calls the current people search: case-insensitive match on name, headline, and location, plus an optional company name match.

Returns total and the matching people: id, full_name, headline, location, current_company, source_count.

get_person

Input: person id from a previous search_people result.

Returns full_name, headline, location, summary, employment (company, title, status), and sources (type, reference).

list_companies

Input: none.

Returns id, name, domain, and industry for companies already stored, capped at the existing list limit.

Rules:

The model may only call these tools.

The model must not generate SQL, choose table names, or invent filter fields that these tools do not accept.

Unknown tool names and unknown arguments are rejected.

A person id that was not returned by search_people in this request is rejected.

0.3 Answer rules

Flow for one message:

1. Read CHAT_PROVIDER and use only that model.
2. Read the user message.
3. Choose one tool, or a JSON intent the backend maps onto one tool.
4. Run the tool against PostgreSQL.
5. Write the reply using only the tool result.

Reply rules:

Name only people present in the tool result.

For "how many" questions, use the database total.

When total is 0, say that no indexed people match. Do not suggest that those employees do not exist.

When a row comes from the fictional demo seed, say that the record is fictional.

Leave unknown fields as unknown. Do not fill in email, phone, seniority, skills, education, or dates the row does not contain.

When the selected provider is down, times out, returns unusable JSON, or is Gemini without an API key, return a clear error and no invented profile. Do not call the other provider.

Follow-up questions work by sending recent conversation with each request. The browser sends the last 6 messages, and the server stores nothing between requests. Each question still runs fresh database lookups. Explicit filter state (add, remove, replace, reset) belongs to Phase 2.

0.4 Chat API

Add one endpoint:

POST /api/v1/chat

Request:

message: the user's question, length-limited.

history: optional list of recent turns, each with role (user or assistant) and content (up to 2000 characters). At most 12 turns are accepted. The backend uses the last 6 to resolve follow-ups.

Response:

reply: the grounded text.

people: the rows used in the reply, including id, full_name, headline, location, and current_company.

sources: source type and reference for those rows, when a person detail lookup was made.

tool: the tool that ran, and its arguments.

provider: the value of CHAT_PROVIDER, ollama or gemini.

Errors:

503 when the selected provider cannot be reached, times out, or returns unusable JSON after one retry.

500 when CHAT_PROVIDER is gemini and the API key is missing, or when CHAT_PROVIDER is not ollama or gemini.

422 when the message is empty or the selected model returns an invalid tool call.

The endpoint stores no sessions. Saved sessions, filter chips, and streaming belong to Phase 2.

0.5 Chat page

Add a /chat page in the Next.js app.

The page includes:

A text box and a send button.

The assistant reply.

Cards for the people returned by the tool, using the same fields as the search results.

Source notes when the response includes them.

Two or three example questions that work against the demo seed, such as "Who works at Example Systems?" and "Find backend engineers in Bengaluru."

A visible label naming the selected provider, Ollama or Gemini.

A visible error when that selected provider is unavailable.

A label when the only matching record is the fictional demo person.

Keep the existing search page working with no model running.

0.6 Data used by the chatbot

Read the current tables only: companies, people, employment_history, source_observations.

Prove the loop with the existing fictional seed (Avery Demo at Example Systems). Adding more fictional rows is optional and must stay labeled fictional.

Phase 0 does not collect new professional data and does not change the source-policy rules.

0.7 Tests

Cover:

search_people finds Avery Demo by name, title, and company after the demo seed runs.

An empty match returns total 0 and a reply that does not name a person.

A follow-up question sends the earlier turns to the router, and the new search reflects the earlier constraints.

A model reply that mentions a person absent from the tool result is discarded and replaced with an error or a database-only fallback.

With CHAT_PROVIDER=ollama, POST /api/v1/chat calls Ollama only. With CHAT_PROVIDER=gemini and a key set, it calls Gemini only. In both cases the reply comes from database rows.

POST /api/v1/chat returns a structured error when the selected provider is unavailable, and when CHAT_PROVIDER=gemini with no API key.

GET /api/v1/people still succeeds when the selected chat model is not running.

0.8 Examples the MVP must pass

Who works at Example Systems?

Expected: Avery Demo, Backend Engineer, fictional.

Find backend engineers in Bengaluru.

Expected: Avery Demo when the seed is loaded.

Who works at a company that is not in the database?

Expected: no indexed match, and no made-up employee.

How many people are indexed?

Expected: the database total.

PHASE 0 COMPLETION GATE

Phase 0 is complete when:

The app runs locally with PostgreSQL.

With CHAT_PROVIDER=ollama, Ollama answers one chat question through POST /api/v1/chat and Gemini is not called.

With CHAT_PROVIDER=gemini and a Gemini key set, Gemini answers the same question through the same tools and Ollama is not called.

The reply and the people list come from database rows.

A question with no matching rows says so.

The fictional seed is labeled fictional in the chat UI.

People search still works when the selected provider is stopped.

The tests in section 0.7 pass.

Result: A chatbot that looks up whoever is already in the database, using whichever provider CHAT_PROVIDER selects.

Left for later phases:

Phase 1 builds source-backed ingestion, the fuller directory, auth, and evidence on every field.

Phase 2 adds embeddings, hybrid search, multi-turn filter memory, streaming, and saved chat sessions.

Phase 3 adds on-demand discovery from approved public sources.
