'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Megaphone, Pencil, Plus, Search, Trash2 } from 'lucide-react';
import AppShell from '@/components/AppShell';
import { deleteCampaign, fetchCampaigns, type Campaign } from '@/lib/api';

export default function CampaignsPage() {
  const [items, setItems] = useState<Campaign[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [draftQuery, setDraftQuery] = useState('');
  const [query, setQuery] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  useEffect(() => {
    setBusy(true);
    setError('');
    void fetchCampaigns({ q: query })
      .then((payload) => setItems(payload.items))
      .catch((err) => {
        setItems([]);
        setError(err instanceof Error ? err.message : 'Failed to load campaigns.');
      })
      .finally(() => setBusy(false));
  }, [query, reloadKey]);

  async function handleDelete(campaign: Campaign) {
    if (!window.confirm(`Delete campaign “${campaign.name}”? Members will be removed from the campaign.`)) {
      return;
    }
    setDeletingId(campaign.id);
    setError('');
    try {
      await deleteCampaign(campaign.id);
      setReloadKey((value) => value + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete campaign.');
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <AppShell section="campaigns" breadcrumb="Campaigns" contentClassName="app-content workspace-content">
      <div className="workspace-split workspace-split-single">
        <section className="people-table-panel" aria-label="Campaigns table">
          <div className="people-table-toolbar">
            <div className="people-table-title">
              <span className="people-table-kicker">Table</span>
              <strong>Campaigns</strong>
            </div>
            <div className="people-table-toolbar-actions">
              <Link href="/campaigns/new" className="people-table-primary-button">
                <Plus size={14} />
                New campaign
              </Link>
              <form
                className="people-table-search"
                onSubmit={(event) => {
                  event.preventDefault();
                  setQuery(draftQuery.trim());
                }}
              >
                <Search size={15} aria-hidden="true" />
                <input
                  aria-label="Search campaigns"
                  placeholder="Search"
                  value={draftQuery}
                  onChange={(e) => setDraftQuery(e.target.value)}
                />
              </form>
            </div>
          </div>

          {error && <p className="error people-table-error">{error}</p>}

          <div className="people-table-scroll">
            <table className="people-table">
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Status</th>
                  <th scope="col">Members</th>
                  <th scope="col">Objective</th>
                  <th scope="col">Created</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.length === 0 && !busy ? (
                  <tr className="people-table-empty-row">
                    <td colSpan={6}>
                      {error ? (
                        'Unable to load campaigns.'
                      ) : (
                        <div className="people-table-empty-state">
                          <span className="people-table-empty-icon" aria-hidden="true">
                            <Megaphone size={20} />
                          </span>
                          <div className="people-table-empty-copy">
                            <strong>No campaigns yet</strong>
                            <p>Create one, then add people from your leads.</p>
                          </div>
                          <div className="people-table-empty-actions">
                            <Link href="/leads" className="people-table-secondary-button">
                              Browse leads
                            </Link>
                            <Link href="/campaigns/new" className="people-table-primary-button">
                              <Plus size={14} />
                              New campaign
                            </Link>
                          </div>
                        </div>
                      )}
                    </td>
                  </tr>
                ) : (
                  items.map((campaign) => (
                    <tr key={campaign.id}>
                      <td>
                        <Link href={`/campaigns/${campaign.id}`} className="campaign-name-link">
                          <span className="people-table-avatar">
                            <Megaphone size={12} />
                          </span>
                          <span>{campaign.name}</span>
                        </Link>
                      </td>
                      <td>
                        <span className={`campaign-status campaign-status-${campaign.status}`}>
                          {campaign.status}
                        </span>
                      </td>
                      <td>{campaign.member_count}</td>
                      <td>{formatObjective(campaign.objective)}</td>
                      <td>{new Date(campaign.created_at).toLocaleDateString()}</td>
                      <td>
                        <div className="people-table-row-actions">
                          <Link
                            href={`/campaigns/${campaign.id}/edit`}
                            className="people-table-icon-button"
                            aria-label={`Edit ${campaign.name}`}
                          >
                            <Pencil size={13} />
                          </Link>
                          <button
                            type="button"
                            className="people-table-icon-button people-table-icon-danger"
                            aria-label={`Delete ${campaign.name}`}
                            disabled={deletingId === campaign.id}
                            onClick={() => void handleDelete(campaign)}
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <footer className="people-table-footer">
            <div className="people-table-range" aria-live="polite">
              {busy ? 'Loading…' : `${items.length} campaign${items.length === 1 ? '' : 's'}`}
            </div>
          </footer>
        </section>
      </div>
    </AppShell>
  );
}

function formatObjective(value: string | null): string {
  if (!value) return '—';
  const labels: Record<string, string> = {
    book_demo: 'Book a demo',
    generate_leads: 'Generate leads',
    reengage_prospects: 'Re-engage prospects',
    partnership: 'Partnership',
    other: 'Other',
  };
  return labels[value] ?? value;
}
