'use client';

import { useEffect, useMemo, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  LoaderCircle,
  Megaphone,
  Pencil,
  Search,
  Target,
  Trash2,
  UserPlus,
} from 'lucide-react';
import type { DirectoryPerson, DirectoryResult } from '@/lib/api';

const PAGE_SIZES = [10, 25, 50, 100] as const;

type PeopleDirectoryTableProps = {
  title: string;
  emptyMessage: string;
  emptyTitle?: string;
  emptyActions?: React.ReactNode;
  loadRows: (params: { q: string; limit: number; offset: number }) => Promise<DirectoryResult>;
  showAddToLeads?: boolean;
  showLeadActions?: boolean;
  leadPersonIds?: Set<number>;
  onAddToLeads?: (person: DirectoryPerson) => Promise<void>;
  onEditLead?: (person: DirectoryPerson) => void;
  onDeleteLead?: (person: DirectoryPerson) => Promise<void>;
  onAddToCampaign?: (person: DirectoryPerson) => void;
  addingPersonId?: number | null;
  reloadKey?: number;
  toolbarActions?: React.ReactNode;
};

export default function PeopleDirectoryTable({
  title,
  emptyMessage,
  emptyTitle,
  emptyActions,
  loadRows,
  showAddToLeads = false,
  showLeadActions = false,
  leadPersonIds,
  onAddToLeads,
  onEditLead,
  onDeleteLead,
  onAddToCampaign,
  addingPersonId = null,
  reloadKey = 0,
  toolbarActions,
}: PeopleDirectoryTableProps) {
  const [query, setQuery] = useState('');
  const [draftQuery, setDraftQuery] = useState('');
  const [data, setData] = useState<DirectoryResult>({ total: 0, items: [] });
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const [pageSize, setPageSize] = useState<(typeof PAGE_SIZES)[number]>(25);
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [actionMessage, setActionMessage] = useState('');
  const [deletingLeadId, setDeletingLeadId] = useState<number | null>(null);

  const totalPages = Math.max(1, Math.ceil(data.total / pageSize) || 1);
  const rangeStart = data.total === 0 ? 0 : (page - 1) * pageSize + 1;
  const rangeEnd = Math.min(page * pageSize, data.total);
  const extraCols = (showAddToLeads ? 1 : 0) + (showLeadActions ? 1 : 0);
  const colSpan = 6 + extraCols;

  const pageLabel = useMemo(
    () => `Page ${Math.min(page, totalPages)} of ${totalPages}`,
    [page, totalPages],
  );

  async function load(nextQuery = query, nextPage = page, nextSize = pageSize) {
    setBusy(true);
    setError('');
    try {
      const payload = await loadRows({
        q: nextQuery,
        limit: nextSize,
        offset: (nextPage - 1) * nextSize,
      });
      setData(payload);
      setSelectedId((current) => {
        if (current && payload.items.some((item) => item.id === current)) return current;
        return payload.items[0]?.id ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load rows');
      setData({ total: 0, items: [] });
      setSelectedId(null);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    setPage(1);
    void load(query, 1, pageSize);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reloadKey]);

  function runSearch(event?: React.FormEvent) {
    event?.preventDefault();
    const nextQuery = draftQuery.trim();
    setQuery(nextQuery);
    setPage(1);
    void load(nextQuery, 1, pageSize);
  }

  function goToPage(nextPage: number) {
    const clamped = Math.min(Math.max(1, nextPage), totalPages);
    setPage(clamped);
    void load(query, clamped, pageSize);
  }

  function changePageSize(nextSize: (typeof PAGE_SIZES)[number]) {
    setPageSize(nextSize);
    setPage(1);
    void load(query, 1, nextSize);
  }

  async function handleAdd(person: DirectoryPerson, event: React.MouseEvent) {
    event.stopPropagation();
    if (!onAddToLeads) return;
    setActionMessage('');
    try {
      await onAddToLeads(person);
      setActionMessage(`${person.full_name} added to leads.`);
    } catch (err) {
      setActionMessage(err instanceof Error ? err.message : 'Could not add lead.');
    }
  }

  async function handleDelete(person: DirectoryPerson, event: React.MouseEvent) {
    event.stopPropagation();
    if (!onDeleteLead || !person.lead_id) return;
    if (!window.confirm(`Remove ${person.full_name} from your leads?`)) return;
    setDeletingLeadId(person.lead_id);
    setActionMessage('');
    try {
      await onDeleteLead(person);
      setActionMessage(`${person.full_name} removed from leads.`);
      await load(query, page, pageSize);
    } catch (err) {
      setActionMessage(err instanceof Error ? err.message : 'Could not delete lead.');
    } finally {
      setDeletingLeadId(null);
    }
  }

  return (
    <section className="people-table-panel" aria-label={`${title} table`}>
      <div className="people-table-toolbar">
        <div className="people-table-title">
          <span className="people-table-kicker">Table</span>
          <strong>{title}</strong>
        </div>
        <div className="people-table-toolbar-actions">
          {toolbarActions}
          <form className="people-table-search" onSubmit={runSearch}>
            <Search size={15} aria-hidden="true" />
            <input
              aria-label={`Search ${title.toLowerCase()}`}
              placeholder="Search"
              value={draftQuery}
              onChange={(e) => setDraftQuery(e.target.value)}
            />
          </form>
        </div>
      </div>

      {error && <p className="error people-table-error">{error}</p>}
      {actionMessage && !error && <p className="people-table-action-message" role="status">{actionMessage}</p>}

      <div className="people-table-scroll" aria-busy={busy}>
        {busy && (
          <div className="people-table-loading" role="status" aria-live="polite">
            <LoaderCircle size={18} className="people-table-loading-spinner" aria-hidden="true" />
            <span>Loading {title.toLowerCase()}…</span>
          </div>
        )}
        <table className={`people-table${busy ? ' people-table-loading-dim' : ''}`}>
          <thead>
            <tr>
              <th scope="col">Name</th>
              <th scope="col">Title</th>
              <th scope="col">Company</th>
              <th scope="col">Location</th>
              <th scope="col">Email</th>
              <th scope="col">Phone</th>
              {showAddToLeads && <th scope="col">Leads</th>}
              {showLeadActions && <th scope="col">Actions</th>}
            </tr>
          </thead>
          <tbody>
            {data.items.length === 0 && !busy ? (
              <tr className="people-table-empty-row">
                <td colSpan={colSpan}>
                  {error ? (
                    'Unable to load rows.'
                  ) : emptyActions ? (
                    <div className="people-table-empty-state">
                      <span className="people-table-empty-icon" aria-hidden="true">
                        <Target size={20} />
                      </span>
                      <div className="people-table-empty-copy">
                        {emptyTitle ? <strong>{emptyTitle}</strong> : null}
                        <p>{emptyMessage}</p>
                      </div>
                      <div className="people-table-empty-actions">{emptyActions}</div>
                    </div>
                  ) : (
                    emptyMessage
                  )}
                </td>
              </tr>
            ) : data.items.length === 0 && busy ? (
              <tr className="people-table-empty-row">
                <td colSpan={colSpan}>
                  <span className="visually-hidden">Loading {title.toLowerCase()}…</span>
                </td>
              </tr>
            ) : (
              data.items.map((person) => {
                const alreadyLead = leadPersonIds?.has(person.id) ?? false;
                return (
                  <tr
                    key={person.id}
                    className={selectedId === person.id ? 'people-table-row-selected' : undefined}
                    onClick={() => setSelectedId(person.id)}
                  >
                    <td>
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
                    </td>
                    <td>{person.headline || '—'}</td>
                    <td>{person.current_company || '—'}</td>
                    <td>{person.location || '—'}</td>
                    <td>{person.email || '—'}</td>
                    <td>{person.phone || '—'}</td>
                    {showAddToLeads && (
                      <td>
                        {alreadyLead ? (
                          <span className="people-table-lead-badge">In leads</span>
                        ) : (
                          <button
                            type="button"
                            className="people-table-lead-button"
                            disabled={addingPersonId === person.id}
                            onClick={(event) => void handleAdd(person, event)}
                          >
                            <UserPlus size={13} />
                            {addingPersonId === person.id ? 'Adding…' : 'Add'}
                          </button>
                        )}
                      </td>
                    )}
                    {showLeadActions && (
                      <td>
                        <div className="people-table-row-actions">
                          {onAddToCampaign && (
                            <button
                              type="button"
                              className="people-table-icon-button"
                              aria-label={`Add ${person.full_name} to campaign`}
                              title="Add to campaign"
                              onClick={(event) => {
                                event.stopPropagation();
                                onAddToCampaign(person);
                              }}
                            >
                              <Megaphone size={13} />
                            </button>
                          )}
                          <button
                            type="button"
                            className="people-table-icon-button"
                            aria-label={`Edit ${person.full_name}`}
                            onClick={(event) => {
                              event.stopPropagation();
                              onEditLead?.(person);
                            }}
                          >
                            <Pencil size={13} />
                          </button>
                          <button
                            type="button"
                            className="people-table-icon-button people-table-icon-danger"
                            aria-label={`Delete ${person.full_name}`}
                            disabled={deletingLeadId === person.lead_id}
                            onClick={(event) => void handleDelete(person, event)}
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      </td>
                    )}
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      <footer className="people-table-footer">
        <label className="people-table-page-size">
          <span>Page Size</span>
          <select
            value={pageSize}
            onChange={(e) => changePageSize(Number(e.target.value) as (typeof PAGE_SIZES)[number])}
            aria-label="Page size"
          >
            {PAGE_SIZES.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
        </label>

        <div className="people-table-range" aria-live="polite">
          {busy ? (
            <span className="people-table-footer-loading">
              <LoaderCircle size={12} className="people-table-loading-spinner" aria-hidden="true" />
              Loading…
            </span>
          ) : (
            `${rangeStart} to ${rangeEnd} of ${data.total}`
          )}
        </div>

        <div className="people-table-pager">
          <button type="button" aria-label="First page" disabled={page <= 1 || busy} onClick={() => goToPage(1)}>
            <ChevronsLeft size={15} />
          </button>
          <button type="button" aria-label="Previous page" disabled={page <= 1 || busy} onClick={() => goToPage(page - 1)}>
            <ChevronLeft size={15} />
          </button>
          <span>{pageLabel}</span>
          <button type="button" aria-label="Next page" disabled={page >= totalPages || busy} onClick={() => goToPage(page + 1)}>
            <ChevronRight size={15} />
          </button>
          <button type="button" aria-label="Last page" disabled={page >= totalPages || busy} onClick={() => goToPage(totalPages)}>
            <ChevronsRight size={15} />
          </button>
        </div>
      </footer>
    </section>
  );
}
