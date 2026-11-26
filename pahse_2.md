PHASE 2 — AI INTELLIGENCE, SEMANTIC SEARCH & RAG

Estimated duration: Weeks 4–5

Primary objective: Convert the working employee directory into a conversational AI-powered discovery system.

Phase completion milestone: Users can ask natural-language questions, receive accurate employee results, and refine searches through follow-up messages.

2.1 Configure a free local AI runtime

Use Ollama for local LLM inference.

Select a small quantized instruction-following model suitable for the available CPU and RAM.

Evaluate candidate models using a fixed test dataset rather than choosing one based solely on published benchmarks.

Benchmark requirements

Measure:

Structured JSON output validity.

Company and title extraction accuracy.

Filter interpretation.

Tool-call reliability.

Hallucination rate.

CPU usage.

Peak memory.

End-to-end latency.

Use constrained structured output, validation and bounded retries.

Never accept LLM-generated professional facts without evidence.

2.2 Implement local embeddings

Use Sentence Transformers with all-MiniLM-L6-v2 initially.

Generate embeddings from:

Professional summaries.

Job descriptions.

Employment descriptions.

Explicitly mentioned technologies and expertise.

Store the embeddings in PostgreSQL through pgvector.

Implement content hashes to regenerate embeddings only when the underlying professional information changes.

Version the embedding model and associated vectors so that model changes do not silently break search relevance.

2.3 Implement semantic search

The vector search service should interpret contextual questions such as:

"Find engineers who have worked on distributed systems."

"Find engineering leaders who have experience building AI-powered applications."

Retrieve semantically relevant records using vector similarity.

Apply hard SQL filters before semantic ranking whenever the user's question contains explicit constraints.

2.4 Implement hybrid retrieval

Combine structured search, full-text search and semantic retrieval.

Recommended workflow:

Apply mandatory company, location and other structured filters.

Retrieve relevant records using full-text search.

Retrieve semantic matches using pgvector.

Combine rankings through Reciprocal Rank Fusion.

Deduplicate candidates.

Retrieve source evidence.

Return ranked records.

Use LLM reranking only if the simpler approach fails a meaningful relevance evaluation.

2.5 Implement natural-language query understanding

The chatbot should translate a user request into a validated search intent.

Example:

User query:

"Find senior backend engineers at Google in Bengaluru who previously worked at Amazon."

Expected structured intent:

{
  "intent": "people_search",
  "filters": {
    "current_company": ["Google"],
    "previous_company": ["Amazon"],
    "location": ["Bengaluru"],
    "seniority": ["Senior"]
  },
  "semantic_query": "Backend engineering",
  "limit": 20
}

The backend resolves text names to canonical entities and validates all filters.

Do not silently introduce unrequested requirements, such as React expertise or a minimum number of years of experience.

2.6 Build the AI tool layer

Implement the following tools:

resolve_company

search_companies

search_people

semantic_search

get_person_profile

get_employment_history

refine_search

get_source_evidence

Additional discovery tools will be activated in Phase 3.

Tools must use backend-controlled parameters and permissions.

The LLM must not generate unrestricted SQL or access arbitrary database tables.

Use a lightweight orchestration layer initially. LangGraph is optional for this phase.

2.7 Implement the RAG pipeline

The complete AI retrieval workflow:

User query → Intent classification → Structured filter extraction → Entity resolution → Retrieval selection → SQL/FTS/vector search → Evidence retrieval → Grounded response generation

The RAG service must:

Retrieve relevant employee records.

Retrieve their supporting source evidence.

Construct a bounded context.

Generate a grounded answer.

Associate every factual claim with its evidence.

Admit when information is unavailable or uncertain.

For exact lookup or counting queries, return deterministic database results without unnecessary LLM summarization.

2.8 Implement conversational memory

Persist chat messages and structured search state independently.

Support:

Adding filters.

Removing filters.

Replacing filters.

Resetting filters.

Switching the target company.

Asking for details about earlier results.

Example conversation:

User: Find engineers at Google.

AI: Returns matching indexed employees.

User: Only show Bengaluru employees.

AI: Adds the Bengaluru location filter.

User: Only people who worked at Amazon before.

AI: Adds the previous-company filter while preserving relevant existing filters.

User: Remove the location restriction.

AI: Removes only the location filter.

Use explicit state transitions rather than relying exclusively on the LLM's interpretation of the entire chat history.

2.9 Build the chatbot interface

Create a dedicated /chat interface with:

Streaming AI responses.

Conversational history.

Suggested example queries.

Employee result cards.

Clickable source references.

Filter chips.

Search refinement controls.

Loading and error states.

Clear evidence and confidence labels.

Use Server-Sent Events for streaming responses where appropriate.

The UI should distinguish confirmed database matches from AI interpretations and uncertain information.

2.10 AI endpoints

Add:

POST /api/v1/chat/sessions

GET /api/v1/chat/sessions/{id}

POST /api/v1/chat/sessions/{id}/messages

GET /api/v1/chat/sessions/{id}/messages

POST /api/v1/search/semantic

POST /api/v1/search/hybrid

Define schemas for intent, filters, citations, search results, response errors and conversational state.

2.11 AI evaluation

Create a manually checked benchmark containing examples of:

Exact company lookup.

Location refinement.

Previous-company search.

Title variations.

Semantic experience matching.

Ambiguous company names.

Follow-up filters.

Unsupported questions.

Contradictory source information.

Prompt injection in retrieved documents.

PHASE 2 COMPLETION GATE

Phase 2 is complete when:

Local LLM inference works without paid APIs.

Structured filter extraction passes the agreed benchmark.

Semantic and hybrid search work reliably.

The chatbot produces source-grounded answers.

Follow-up questions update search state correctly.

The system does not invent employee identities or unsupported professional details.

Standard structured search remains usable when AI inference is disabled.

AI search latency and memory usage are measured and acceptable for the local hardware.

Result: A working AI-powered professional search platform with RAG and conversational intelligence.