'use client';
import Link from 'next/link';
import { KeyboardEvent, useEffect, useRef, useState } from 'react';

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

type ChatResponse = {
  reply: string;
  people: ChatPerson[];
  web_sources?: WebSource[];
  provider: 'ollama' | 'gemini';
  has_fictional_data: boolean;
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
  'Who works at Example Systems?',
  'Find backend engineers in Bengaluru.',
  'How many people are indexed?',
];

export default function ChatPage() {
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

    // Send only completed turns, so error bubbles are not treated as conversation.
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
      setMessages((prev) => [
        ...prev,
        { id: nextId.current++, role: 'assistant', content: data.reply, data },
      ]);
    } catch (err) {
      const text =
        err instanceof TypeError
          ? 'Could not reach the API. Check that it is running.'
          : err instanceof Error
            ? err.message
            : 'Chat request failed';
      setMessages((prev) => [
        ...prev,
        { id: nextId.current++, role: 'assistant', content: text, error: true },
      ]);
    } finally {
      setBusy(false);
    }
  }

  function onComposerKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends; Shift+Enter adds a new line; ignore Enter while an IME is composing.
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send();
    }
  }

  return (
    <main className="page">
      <header>
        <div className="header-left">
          <Link href="/" className="wordmark">
            <span className="symbol">✦</span> PeopleGraph <span className="accent">AI</span>
          </Link>
          <nav className="nav" aria-label="Primary">
            <Link href="/">People Search</Link>
            <Link href="/chat" className="active">AI Chat</Link>
          </nav>
        </div>
      </header>

      <section className="panel chat-shell">
        <div className="thread">
          {messages.length === 0 && !busy && (
            <div className="empty">
              <p>Ask about the people and companies in your database. Follow-up questions work too.</p>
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
              <AssistantMessage key={m.id} msg={m} />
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
        <div className="composer-foot">
          <button type="button" className="link-btn" onClick={() => setMessages([])} disabled={busy}>
            New chat
          </button>
        </div>
      </section>
    </main>
  );
}

function AssistantMessage({ msg }: { msg: Message }) {
  if (msg.error || !msg.data) {
    return <div className="msg msg-assistant msg-error">{msg.content}</div>;
  }
  const d = msg.data;
  return (
    <div className="msg msg-assistant">
      <p className="reply-text">{d.reply}</p>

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
                <div className="avatar">{p.full_name.split(' ').map((w) => w[0]).slice(0, 2).join('')}</div>
                <div>
                  <h3>{p.full_name}</h3>
                  {subtitle && <p>{subtitle}</p>}
                  {p.location && <small>{p.location}</small>}
                  {(p.email || p.phone) && <small className="contact">{[p.email, p.phone].filter(Boolean).join(' · ')}</small>}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
