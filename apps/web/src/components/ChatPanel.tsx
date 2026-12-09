'use client';
import { KeyboardEvent, useEffect, useRef, useState } from 'react';
import { createManualLead } from '@/lib/api';

type ChatPerson = {
  id: number;
  full_name: string;
  headline: string | null;
  location: string | null;
  email: string | null;
  phone: string | null;
  current_company: string | null;
  source_count: number;
  is_fictional: boolean;
};

type WebSource = { title: string; url: string };

type ExternalRole = {
  company: string | null;
  title: string | null;
};

type ExternalEducation = {
  school: string | null;
  degree: string | null;
};

type ExternalPerson = {
  crustdata_person_id: number | null;
  full_name: string;
  headline: string | null;
  current_title: string | null;
  current_company?: string | null;
  summary?: string | null;
  location: string | null;
  city?: string | null;
  state?: string | null;
  country?: string | null;
  languages?: string[];
  current_roles?: ExternalRole[];
  past_roles?: ExternalRole[];
  education?: ExternalEducation[];
  profile_url: string | null;
  email?: string | null;
  email_status?: string | null;
  phone?: string | null;
  source: 'crustdata' | 'gemini';
};

type DataOrigin = 'directory' | 'crustdata' | 'gemini' | 'ollama';

type ChatResponse = {
  reply: string;
  people: ChatPerson[];
  web_sources?: WebSource[];
  external_people?: ExternalPerson[];
  provider: 'ollama' | 'gemini';
  data_origin?: DataOrigin;
  has_fictional_data: boolean;
};

type EnrichContactOut = {
  crustdata_person_id: number | null;
  email: string | null;
  email_status: string | null;
  phone: string | null;
};

const ORIGIN_LABEL: Record<DataOrigin, string> = {
  directory: 'Directory',
  crustdata: 'People search',
  gemini: 'Gemini',
  ollama: 'Ollama',
};

type Message = {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  data?: ChatResponse;
  error?: boolean;
};

const API = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';
const MAX_HISTORY_TURNS = 6;
const MAX_MESSAGE_CHARS = 500;

const EXAMPLES = [
  'Who is the CEO of Creware Technologies?',
  'Find founders in Bengaluru.',
  'Find people at Creware.',
];

export default function ChatPanel() {
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const nextId = useRef(1);
  const threadEnd = useRef<HTMLDivElement>(null);

  useEffect(() => {
    threadEnd.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, busy]);

  async function send(text = input) {
    const trimmed = text.trim();
    if (!trimmed || busy) return;

    const history = messages
      .filter((m) => !m.error)
      .slice(-MAX_HISTORY_TURNS)
      .map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, { id: nextId.current++, role: 'user', content: trimmed }]);
    setInput('');
    setBusy(true);

    try {
      const res = await fetch(`${API}/api/v1/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: trimmed, history }),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        const detail = body && typeof body.detail === 'string' ? body.detail : `API returned ${res.status}`;
        throw new Error(detail);
      }
      const data = body as ChatResponse;
      setMessages((prev) => [...prev, { id: nextId.current++, role: 'assistant', content: data.reply, data }]);
    } catch (err) {
      const text =
        err instanceof TypeError
          ? 'Could not reach the API. Check that it is running.'
          : err instanceof Error
            ? err.message
            : 'Chat request failed';
      setMessages((prev) => [...prev, { id: nextId.current++, role: 'assistant', content: text, error: true }]);
    } finally {
      setBusy(false);
    }
  }

  function patchExternalPerson(messageId: number, personIndex: number, patch: Partial<ExternalPerson>) {
    setMessages((prev) =>
      prev.map((m) => {
        if (m.id !== messageId || !m.data?.external_people) return m;
        const external_people = m.data.external_people.map((person, index) =>
          index === personIndex ? { ...person, ...patch } : person,
        );
        return { ...m, data: { ...m.data, external_people } };
      }),
    );
  }

  function onComposerKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send();
    }
  }

  return (
    <section className="panel pane chat-shell profile-card" aria-label="AI Chat">
      <div className="pane-head">
        <div className="card-heading">
          <div>
            <h2 className="pane-title">AI chat</h2>
            <p>Ask about people and companies. Follow-up questions work too.</p>
          </div>
        </div>
        <button type="button" className="link-btn" onClick={() => setMessages([])} disabled={busy || messages.length === 0}>
          New chat
        </button>
      </div>
      <div className="thread">
        {messages.length === 0 && !busy && (
          <div className="empty">
            <p>Ask about people and companies. Follow-up questions work too.</p>
            <div className="examples" aria-label="Example questions">
              {EXAMPLES.map((example) => (
                <button key={example} type="button" className="example-chip" onClick={() => send(example)}>
                  {example}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) =>
          m.role === 'user' ? (
            <div className="msg msg-user" key={m.id}>
              {m.content}
            </div>
          ) : (
            <AssistantMessage key={m.id} msg={m} onEnrichPerson={patchExternalPerson} />
          ),
        )}

        {busy && <div className="msg msg-assistant msg-typing">Thinking…</div>}
        <div ref={threadEnd} />
      </div>

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <textarea
          aria-label="Message"
          placeholder="Ask a question or a follow-up…"
          rows={1}
          maxLength={MAX_MESSAGE_CHARS}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={onComposerKeyDown}
        />
        <button disabled={busy || !input.trim()} type="submit">
          Send
        </button>
      </form>
    </section>
  );
}

function stripMarkdown(text: string): string {
  return text
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*\*/g, '')
    .replace(/^#{1,6}\s*/gm, '')
    .replace(/^\s*[-*+]\s+/gm, '')
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '$1')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

function originFromResponse(d: ChatResponse): DataOrigin {
  if (d.data_origin) return d.data_origin;
  if ((d.external_people?.length ?? 0) > 0 && d.external_people!.some((p) => p.source === 'crustdata')) {
    return 'crustdata';
  }
  if ((d.web_sources?.length ?? 0) > 0 || d.external_people?.some((p) => p.source === 'gemini')) {
    return 'gemini';
  }
  if (d.people.length > 0) return 'directory';
  return d.provider;
}

function AssistantMessage({
  msg,
  onEnrichPerson,
}: {
  msg: Message;
  onEnrichPerson: (messageId: number, personIndex: number, patch: Partial<ExternalPerson>) => void;
}) {
  if (msg.error || !msg.data) {
    return <div className="msg msg-assistant msg-error">{msg.content}</div>;
  }
  const d = msg.data;
  const origin = originFromResponse(d);
  return (
    <div className="msg msg-assistant">
      <div className="reply-meta">
        <span className={`origin-capsule origin-${origin}`}>{ORIGIN_LABEL[origin]}</span>
      </div>
      <p className="reply-text">{stripMarkdown(d.reply)}</p>

      {(d.external_people?.length ?? 0) > 0 && (
        <div className="results">
          {d.external_people!.map((p, index) => (
            <ExternalPersonCard
              key={p.crustdata_person_id ?? `${p.full_name}-${index}`}
              person={p}
              onEnriched={(patch) => onEnrichPerson(msg.id, index, patch)}
            />
          ))}
        </div>
      )}

      {(d.web_sources?.length ?? 0) > 0 && (
        <ul className="web-sources">
          {d.web_sources!.map((source) => (
            <li key={source.url}>
              <a href={source.url} target="_blank" rel="noreferrer">
                {source.title}
              </a>
            </li>
          ))}
        </ul>
      )}

      {d.people.length > 0 && (
        <div className="results">
          {d.people.map((p) => {
            const subtitle = [p.headline, p.current_company].filter(Boolean).join(' · ');
            return (
              <article className="person" key={p.id}>
                <div className="avatar">
                  {p.full_name
                    .split(' ')
                    .map((w) => w[0])
                    .slice(0, 2)
                    .join('')}
                </div>
                <div>
                  <h3>{p.full_name}</h3>
                  {subtitle && <p>{subtitle}</p>}
                  {p.location && <small>{p.location}</small>}
                  {(p.email || p.phone) && (
                    <small className="contact">{[p.email, p.phone].filter(Boolean).join(' · ')}</small>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}

function formatRole(role: ExternalRole): string {
  return [role.title, role.company].filter(Boolean).join(' @ ') || '—';
}

function formatEducation(item: ExternalEducation): string {
  return [item.degree, item.school].filter(Boolean).join(' · ') || '—';
}

function ExternalPersonCard({
  person,
  onEnriched,
}: {
  person: ExternalPerson;
  onEnriched: (patch: Partial<ExternalPerson>) => void;
}) {
  const [loading, setLoading] = useState(false);
  const [addingLead, setAddingLead] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [checked, setChecked] = useState(false);
  const [addedToLeads, setAddedToLeads] = useState(false);
  const canEnrich = !person.email && Boolean(person.crustdata_person_id || person.profile_url);
  const title = person.current_title || person.headline;
  const company = person.current_company;
  const languages = person.languages ?? [];
  const pastRoles = (person.past_roles ?? []).slice(0, 3).map(formatRole);
  const education = (person.education ?? []).slice(0, 3).map(formatEducation);
  const locationDetail = [person.city, person.state, person.country].filter(Boolean).join(' · ');

  async function getEmail() {
    if (loading || !canEnrich) return;
    setLoading(true);
    setError(null);
    setStatus(null);
    try {
      const res = await fetch(`${API}/api/v1/chat/enrich-contact`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          crustdata_person_id: person.crustdata_person_id,
          profile_url: person.profile_url,
        }),
      });
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        const detail = body && typeof body.detail === 'string' ? body.detail : `API returned ${res.status}`;
        throw new Error(detail);
      }
      const data = body as EnrichContactOut;
      setChecked(true);
      onEnriched({
        email: data.email,
        email_status: data.email_status,
        phone: data.phone ?? person.phone,
        crustdata_person_id: data.crustdata_person_id ?? person.crustdata_person_id,
      });
      if (!data.email) {
        setError('No email found');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not fetch email');
    } finally {
      setLoading(false);
    }
  }

  async function addToLeads() {
    if (addingLead || addedToLeads) return;
    setAddingLead(true);
    setError(null);
    setStatus(null);
    try {
      await createManualLead({
        full_name: person.full_name,
        headline: person.current_title || person.headline || undefined,
        company: person.current_company || undefined,
        location: person.location || undefined,
        email: person.email || undefined,
        phone: person.phone || undefined,
      });
      setAddedToLeads(true);
      setStatus('Added to leads');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add to leads');
    } finally {
      setAddingLead(false);
    }
  }

  return (
    <article className="person person-detailed">
      <div className="avatar">
        {person.full_name
          .split(' ')
          .map((w) => w[0])
          .slice(0, 2)
          .join('')}
      </div>
      <div>
        <h3>{person.full_name}</h3>
        {title && (
          <p>
            {title}
            {company ? ` at ${company}` : ''}
          </p>
        )}
        {person.headline && person.headline !== title && <small>{person.headline}</small>}
        {person.summary && <small className="person-summary">{person.summary}</small>}
        {person.location && <small>{person.location}</small>}
        {locationDetail && locationDetail !== person.location && <small>{locationDetail}</small>}
        {languages.length > 0 && <small>Languages: {languages.join(', ')}</small>}
        {education.length > 0 && <small>Education: {education.join('; ')}</small>}
        {pastRoles.length > 0 && <small>Past: {pastRoles.join('; ')}</small>}
        <small className="contact">
          {person.email
            ? `${person.email}${person.email_status ? ` (${person.email_status})` : ''}`
            : 'Email unavailable'}
          {' · '}
          {person.phone || 'Phone unavailable'}
        </small>
        <div className="person-actions">
          {canEnrich && !checked && (
            <button type="button" className="enrich-btn" onClick={getEmail} disabled={loading || addingLead}>
              {loading ? 'Getting email…' : 'Get email'}
            </button>
          )}
          {person.profile_url && (
            <a
              href={person.profile_url}
              target="_blank"
              rel="noreferrer"
              className="enrich-btn"
            >
              LinkedIn
            </a>
          )}
          <button
            type="button"
            className="enrich-btn"
            onClick={addToLeads}
            disabled={addingLead || addedToLeads || loading}
          >
            {addingLead ? 'Adding…' : addedToLeads ? 'Added to leads' : 'Add to lead'}
          </button>
        </div>
        {status && <small className="enrich-status">{status}</small>}
        {error && <small className="enrich-error">{error}</small>}
      </div>
    </article>
  );
}
