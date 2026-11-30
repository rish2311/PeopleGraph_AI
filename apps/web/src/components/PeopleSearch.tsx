'use client';
import { useEffect, useState } from 'react';

type Person = {
  id: number;
  full_name: string;
  headline: string | null;
  location: string | null;
  email: string | null;
  phone: string | null;
  current_company: string | null;
  source_count: number;
};
type SearchResult = { total: number; items: Person[] };
const API = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

export default function PeopleSearch() {
  const [query, setQuery] = useState('');
  const [company, setCompany] = useState('');
  const [data, setData] = useState<SearchResult>({ total: 0, items: [] });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function search(q = query, c = company) {
    setBusy(true);
    setError('');
    try {
      const p = new URLSearchParams({ q, company: c });
      const res = await fetch(`${API}/api/v1/people?${p.toString()}`);
      if (!res.ok) throw new Error(`API returned ${res.status}`);
      setData(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Search failed');
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    search('', '');
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <section className="panel pane" aria-label="People Search">
      <h2 className="pane-title">People Search</h2>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          search();
        }}
        className="search-row"
      >
        <input
          aria-label="Name, title, or location"
          placeholder="Name, title, or location"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <input
          aria-label="Company"
          placeholder="Company (optional)"
          value={company}
          onChange={(e) => setCompany(e.target.value)}
        />
        <button disabled={busy} type="submit">
          {busy ? 'Searching…' : 'Search'}
        </button>
      </form>
      <div className="result-head">
        <span>
          {data.total} record{data.total === 1 ? '' : 's'}
        </span>
      </div>
      {error && <p className="error">{error}. Check that the API is running.</p>}
      <div className="pane-scroll">
        {data.items.length === 0 && !busy && !error && (
          <div className="empty">No indexed people match this search.</div>
        )}
        <div className="results">
          {data.items.map((p) => (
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
                <p>
                  {p.headline || 'Role not available'} · {p.current_company || 'Employer unverified'}
                </p>
                <small>{p.location || 'Location unavailable'}</small>
                {(p.email || p.phone) && (
                  <small className="contact">{[p.email, p.phone].filter(Boolean).join(' · ')}</small>
                )}
              </div>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
