'use client';

import { useMemo, useState } from 'react';
import { ExternalLink, Mail, Search, UserPlus } from 'lucide-react';
import {
  createManualLead,
  enrichCrustdataContact,
  searchCrustdataPeople,
  type CrustdataPerson,
  type CrustdataSearchFilters,
} from '@/lib/api';

const EMPTY_FILTERS: CrustdataSearchFilters = {
  name: '',
  company: '',
  title: '',
  country: '',
  city: '',
};

function formatRole(role: { company: string | null; title: string | null }): string {
  return [role.title, role.company].filter(Boolean).join(' @ ') || '—';
}

function formatEducation(item: { school: string | null; degree: string | null }): string {
  return [item.degree, item.school].filter(Boolean).join(' · ') || '—';
}

export default function CrustdataSearch() {
  const [draft, setDraft] = useState<CrustdataSearchFilters>(EMPTY_FILTERS);
  const [applied, setApplied] = useState<CrustdataSearchFilters | null>(null);
  const [items, setItems] = useState<CrustdataPerson[]>([]);
  const [total, setTotal] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [actionMessage, setActionMessage] = useState('');
  const [enrichingKey, setEnrichingKey] = useState<string | null>(null);
  const [addingKey, setAddingKey] = useState<string | null>(null);
  const [addedKeys, setAddedKeys] = useState<Set<string>>(new Set());

  const hasFilter = useMemo(
    () =>
      Boolean(
        draft.name?.trim() ||
          draft.company?.trim() ||
          draft.title?.trim() ||
          draft.country?.trim() ||
          draft.city?.trim(),
      ),
    [draft],
  );

  function personKey(person: CrustdataPerson, index: number): string {
    return String(person.crustdata_person_id ?? `${person.full_name}-${index}`);
  }

  async function runSearch(event?: React.FormEvent) {
    event?.preventDefault();
    if (!hasFilter || busy) return;

    const next: CrustdataSearchFilters = {
      name: draft.name?.trim() ?? '',
      company: draft.company?.trim() ?? '',
      title: draft.title?.trim() ?? '',
      country: draft.country?.trim() ?? '',
      city: draft.city?.trim() ?? '',
      limit: 25,
    };

    setBusy(true);
    setError('');
    setActionMessage('');
    setApplied(next);
    try {
      const payload = await searchCrustdataPeople(next);
      setItems(payload.items);
      setTotal(payload.total);
      if (payload.items.length === 0) {
        setActionMessage('No people matched these filters.');
      }
    } catch (err) {
      setItems([]);
      setTotal(0);
      setError(err instanceof Error ? err.message : 'Crustdata search failed.');
    } finally {
      setBusy(false);
    }
  }

  function clearFilters() {
    setDraft(EMPTY_FILTERS);
    setApplied(null);
    setItems([]);
    setTotal(0);
    setError('');
    setActionMessage('');
  }

  async function handleGetEmail(person: CrustdataPerson, index: number) {
    const key = personKey(person, index);
    if (enrichingKey || (!person.crustdata_person_id && !person.profile_url)) return;
    setEnrichingKey(key);
    setError('');
    setActionMessage('');
    try {
      const data = await enrichCrustdataContact({
        crustdata_person_id: person.crustdata_person_id,
        profile_url: person.profile_url,
      });
      setItems((current) =>
        current.map((row, rowIndex) =>
          personKey(row, rowIndex) === key
            ? {
                ...row,
                email: data.email,
                email_status: data.email_status,
                phone: data.phone ?? row.phone,
                crustdata_person_id: data.crustdata_person_id ?? row.crustdata_person_id,
              }
            : row,
        ),
      );
      setActionMessage(data.email ? `Email found for ${person.full_name}.` : `No email found for ${person.full_name}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not fetch email.');
    } finally {
      setEnrichingKey(null);
    }
  }

  async function handleAddToLeads(person: CrustdataPerson, index: number) {
    const key = personKey(person, index);
    if (addingKey || addedKeys.has(key)) return;
    setAddingKey(key);
    setError('');
    setActionMessage('');
    try {
      await createManualLead({
        full_name: person.full_name,
        headline: person.current_title || person.headline || undefined,
        company: person.current_company || undefined,
        location: person.location || undefined,
        email: person.email || undefined,
        phone: person.phone || undefined,
      });
      setAddedKeys((current) => new Set(current).add(key));
      setActionMessage(`Added ${person.full_name} to leads.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add to leads.');
    } finally {
      setAddingKey(null);
    }
  }

  return (
    <section className="people-table-panel crustdata-search-panel" aria-label="Crustdata people search">
      <div className="people-table-toolbar">
        <div className="people-table-title">
          <span className="people-table-kicker">Crustdata</span>
          <strong>People search</strong>
        </div>
      </div>

      <form className="crustdata-filter-form" onSubmit={runSearch}>
        <div className="crustdata-filter-grid">
          <label>
            <span>Name</span>
            <input
              value={draft.name ?? ''}
              onChange={(e) => setDraft((current) => ({ ...current, name: e.target.value }))}
              placeholder="e.g. Priya Shah"
              autoComplete="off"
            />
          </label>
          <label>
            <span>Company</span>
            <input
              value={draft.company ?? ''}
              onChange={(e) => setDraft((current) => ({ ...current, company: e.target.value }))}
              placeholder="e.g. Synapse"
              autoComplete="off"
            />
          </label>
          <label>
            <span>Title</span>
            <input
              value={draft.title ?? ''}
              onChange={(e) => setDraft((current) => ({ ...current, title: e.target.value }))}
              placeholder="e.g. CEO, Founder"
              autoComplete="off"
            />
          </label>
          <label>
            <span>Country</span>
            <input
              value={draft.country ?? ''}
              onChange={(e) => setDraft((current) => ({ ...current, country: e.target.value }))}
              placeholder="e.g. India"
              autoComplete="off"
            />
          </label>
          <label>
            <span>City</span>
            <input
              value={draft.city ?? ''}
              onChange={(e) => setDraft((current) => ({ ...current, city: e.target.value }))}
              placeholder="e.g. Bengaluru"
              autoComplete="off"
            />
          </label>
        </div>
        <div className="crustdata-filter-actions">
          <button type="submit" className="people-table-primary-button" disabled={!hasFilter || busy}>
            <Search size={14} />
            {busy ? 'Searching…' : 'Search Crustdata'}
          </button>
          <button
            type="button"
            className="people-table-secondary-button"
            onClick={clearFilters}
            disabled={busy || (!hasFilter && items.length === 0 && !error)}
          >
            Clear
          </button>
        </div>
      </form>

      {error && <p className="error people-table-error">{error}</p>}
      {actionMessage && !error && (
        <p className="people-table-action-message" role="status">
          {actionMessage}
        </p>
      )}

      <div className="people-table-scroll">
        <table className="people-table crustdata-results-table">
          <thead>
            <tr>
              <th scope="col">Person</th>
              <th scope="col">Role</th>
              <th scope="col">Location</th>
              <th scope="col">Contact</th>
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && !busy ? (
              <tr className="people-table-empty-row">
                <td colSpan={5}>
                  {applied
                    ? 'No people matched these filters.'
                    : 'Set at least one filter and search Crustdata.'}
                </td>
              </tr>
            ) : (
              items.map((person, index) => {
                const key = personKey(person, index);
                const title = person.current_title || person.headline || '—';
                const canEnrich = !person.email && Boolean(person.crustdata_person_id || person.profile_url);
                const added = addedKeys.has(key);
                const pastPreview = person.past_roles.slice(0, 3).map(formatRole);
                const educationPreview = person.education.slice(0, 3).map(formatEducation);
                return (
                  <tr key={key}>
                    <td>
                      <div className="crustdata-person-cell">
                        <div className="people-table-name">
                          <span className="people-table-avatar">
                            {person.full_name
                              .split(' ')
                              .map((w) => w[0])
                              .slice(0, 2)
                              .join('')}
                          </span>
                          <span>{person.full_name}</span>
                        </div>
                        {person.headline && person.headline !== person.current_title && (
                          <p className="crustdata-person-meta">{person.headline}</p>
                        )}
                        {person.summary && <p className="crustdata-person-summary">{person.summary}</p>}
                        {person.languages.length > 0 && (
                          <p className="crustdata-person-meta">Languages: {person.languages.join(', ')}</p>
                        )}
                        {educationPreview.length > 0 && (
                          <p className="crustdata-person-meta">Education: {educationPreview.join('; ')}</p>
                        )}
                        {pastPreview.length > 0 && (
                          <p className="crustdata-person-meta">Past: {pastPreview.join('; ')}</p>
                        )}
                      </div>
                    </td>
                    <td>
                      <div className="crustdata-person-cell">
                        <strong>{title}</strong>
                        <span>{person.current_company || '—'}</span>
                        {person.current_roles.length > 1 &&
                          person.current_roles.slice(1).map((role, roleIndex) => (
                            <span key={`${key}-role-${roleIndex}`}>{formatRole(role)}</span>
                          ))}
                      </div>
                    </td>
                    <td>
                      <div className="crustdata-person-cell">
                        <span>{person.location || '—'}</span>
                        {(person.city || person.state || person.country) && (
                          <span className="crustdata-person-meta">
                            {[person.city, person.state, person.country].filter(Boolean).join(' · ')}
                          </span>
                        )}
                      </div>
                    </td>
                    <td>
                      <div className="crustdata-person-cell">
                        <span>
                          {person.email
                            ? `${person.email}${person.email_status ? ` (${person.email_status})` : ''}`
                            : 'Email unavailable'}
                        </span>
                        <span>{person.phone || 'Phone unavailable'}</span>
                      </div>
                    </td>
                    <td className="campaign-members-actions">
                      <div className="people-table-row-actions">
                        {canEnrich && (
                          <button
                            type="button"
                            className="people-table-lead-button"
                            disabled={enrichingKey === key || addingKey === key}
                            onClick={() => void handleGetEmail(person, index)}
                          >
                            <Mail size={13} />
                            {enrichingKey === key ? 'Getting…' : 'Get email'}
                          </button>
                        )}
                        {person.profile_url && (
                          <a
                            href={person.profile_url}
                            target="_blank"
                            rel="noreferrer"
                            className="people-table-lead-button"
                            aria-label={`Open LinkedIn for ${person.full_name}`}
                            title="Open LinkedIn"
                          >
                            <ExternalLink size={13} />
                            LinkedIn
                          </a>
                        )}
                        <button
                          type="button"
                          className="people-table-lead-button"
                          disabled={addingKey === key || added || enrichingKey === key}
                          onClick={() => void handleAddToLeads(person, index)}
                        >
                          <UserPlus size={13} />
                          {addingKey === key ? 'Adding…' : added ? 'Added' : 'Add to lead'}
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      <footer className="people-table-footer">
        <div className="people-table-range" aria-live="polite">
          {busy
            ? 'Searching…'
            : applied
              ? `${items.length} shown${total > items.length ? ` of ${total}` : ''}`
              : 'Ready'}
        </div>
      </footer>
    </section>
  );
}
