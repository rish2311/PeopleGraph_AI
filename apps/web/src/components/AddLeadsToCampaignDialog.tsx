'use client';

import { useEffect, useState } from 'react';
import { UserPlus, X } from 'lucide-react';
import { addLeadToCampaign, fetchLeads, type DirectoryPerson } from '@/lib/api';

type AddLeadsToCampaignDialogProps = {
  open: boolean;
  campaignId: number;
  existingPersonIds: Set<number>;
  onClose: () => void;
  onAdded: () => void;
};

export default function AddLeadsToCampaignDialog({
  open,
  campaignId,
  existingPersonIds,
  onClose,
  onAdded,
}: AddLeadsToCampaignDialogProps) {
  const [leads, setLeads] = useState<DirectoryPerson[]>([]);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');

  useEffect(() => {
    if (!open) return;
    setError('');
    setQuery('');
    setLoading(true);
    void fetchLeads({ q: '', limit: 100, offset: 0 })
      .then((payload) => setLeads(payload.items))
      .catch((err) => {
        setLeads([]);
        setError(err instanceof Error ? err.message : 'Failed to load leads.');
      })
      .finally(() => setLoading(false));
  }, [open]);

  if (!open) return null;

  const available = leads.filter((lead) => {
    if (existingPersonIds.has(lead.id)) return false;
    const term = query.trim().toLowerCase();
    if (!term) return true;
    return (
      lead.full_name.toLowerCase().includes(term) ||
      (lead.email?.toLowerCase().includes(term) ?? false) ||
      (lead.headline?.toLowerCase().includes(term) ?? false)
    );
  });

  async function handleAdd(person: DirectoryPerson) {
    setBusyId(person.id);
    setError('');
    try {
      await addLeadToCampaign(campaignId, person.id);
      onAdded();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add lead.');
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="manual-lead-backdrop" role="presentation" onClick={onClose}>
      <div
        className="manual-lead-dialog campaign-picker-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-leads-campaign-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="manual-lead-header">
          <div>
            <h2 id="add-leads-campaign-title">Add leads</h2>
            <p>Choose people from your leads to include in this campaign.</p>
          </div>
          <button type="button" className="manual-lead-close" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </div>

        <div className="manual-lead-form">
          <label>
            Search leads
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Name, email, title…"
            />
          </label>

          {error && <p className="error">{error}</p>}

          <div className="campaign-picker-list">
            {loading ? (
              <p className="campaign-dialog-hint">Loading leads…</p>
            ) : available.length === 0 ? (
              <p className="campaign-dialog-hint">
                {leads.length === 0
                  ? 'No leads yet. Add people from the Leads page first.'
                  : 'All matching leads are already in this campaign.'}
              </p>
            ) : (
              available.map((lead) => (
                <div key={lead.id} className="campaign-picker-row">
                  <div>
                    <strong>{lead.full_name}</strong>
                    <span>
                      {[lead.headline, lead.current_company].filter(Boolean).join(' · ') || 'No title'}
                    </span>
                  </div>
                  <button
                    type="button"
                    className="people-table-lead-button"
                    disabled={busyId === lead.id}
                    onClick={() => void handleAdd(lead)}
                  >
                    <UserPlus size={13} />
                    {busyId === lead.id ? 'Adding…' : 'Add'}
                  </button>
                </div>
              ))
            )}
          </div>

          <div className="manual-lead-actions">
            <button type="button" className="manual-lead-cancel" onClick={onClose}>
              Done
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
