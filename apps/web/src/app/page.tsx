'use client';
import Link from 'next/link';
import { useEffect, useState } from 'react';

type Person = { id: number; full_name: string; headline: string | null; location: string | null; email: string | null; phone: string | null; current_company: string | null; source_count: number };
type SearchResult = { total: number; items: Person[] };
const API = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

export default function Home() {
  const [query, setQuery] = useState('');
  const [company, setCompany] = useState('');
  const [data, setData] = useState<SearchResult>({total: 0, items: []});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function search(q = query, c = company) {
    setBusy(true); setError('');
    try {
      const p = new URLSearchParams({q, company: c});
      const res = await fetch(`${API}/api/v1/people?${p.toString()}`);
      if (!res.ok) throw new Error(`API returned ${res.status}`);
      setData(await res.json());
    } catch (err) { setError(err instanceof Error ? err.message : 'Search failed'); }
    finally { setBusy(false); }
  }

  useEffect(() => { search('', ''); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return <main className="page">
    <header>
      <div className="header-left">
        <Link href="/" className="wordmark"><span className="symbol">✦</span> PeopleGraph <span className="accent">AI</span></Link>
        <nav className="nav" aria-label="Primary">
          <Link href="/" className="active">People Search</Link>
          <Link href="/chat">AI Chat</Link>
        </nav>
      </div>
      <span className="tag">Phase 0 + Phase 1 starter</span>
    </header>
    <section className="hero">
      <p className="eyebrow">OPEN-SOURCE · FREE-FIRST</p>
      <h1>Discover professionals.<br/><span>With evidence, not guesses.</span></h1>
      <p className="description">An extensible foundation for employee discovery, structured search, and AI-powered research. No paid API required for the local stack.</p>
    </section>
    <section className="panel">
      <form onSubmit={e => { e.preventDefault(); search(); }} className="search-row">
        <input aria-label="Name, title, or location" placeholder="Name, title, or location" value={query} onChange={e => setQuery(e.target.value)}/>
        <input aria-label="Company" placeholder="Company (optional)" value={company} onChange={e => setCompany(e.target.value)}/>
        <button disabled={busy} type="submit">{busy ? 'Searching…' : 'Search people'}</button>
      </form>
      <div className="result-head"><h2>Indexed people</h2><span>{data.total} record{data.total === 1 ? '' : 's'}</span></div>
      {error && <p className="error">{error}. Check that the API is running.</p>}
      {data.items.length === 0 && !busy && !error && <div className="empty">No indexed people yet. Run the optional synthetic demo seed or build your source-backed ingestion pipeline.</div>}
      <div className="results">
        {data.items.map(p => <article className="person" key={p.id}>
          <div className="avatar">{p.full_name.split(' ').map(w => w[0]).slice(0, 2).join('')}</div>
          <div>
            <h3>{p.full_name}</h3>
            <p>{p.headline || 'Role not available'} · {p.current_company || 'Employer unverified'}</p>
            <small>{p.location || 'Location unavailable'}</small>
            {(p.email || p.phone) && <small className="contact">{[p.email, p.phone].filter(Boolean).join(' · ')}</small>}
          </div>
        </article>)}
      </div>
    </section>
    <footer>Starter project · Data in the demo seed is fictional. Only publish source-backed, permitted records.</footer>
  </main>;
}
