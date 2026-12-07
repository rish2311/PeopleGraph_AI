'use client';

import { useEffect, useState } from 'react';
import { Megaphone, X } from 'lucide-react';
import {
  addLeadToCampaign,
  fetchCampaigns,
  type Campaign,
  type DirectoryPerson,
} from '@/lib/api';

type AddToCampaignDialogProps = {
  open: boolean;
  person: DirectoryPerson | null;
  onClose: () => void;
  onAdded?: () => void;
};

export default function AddToCampaignDialog({ open, person, onClose, onAdded }: AddToCampaignDialogProps) {
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [selectedId, setSelectedId] = useState<number | null>(null);

  useEffect(() => {
    if (!open || !person) return;
    setError('');
    setMessage('');
    setSelectedId(null);
    setLoading(true);
    void fetchCampaigns()
      .then((payload) => {
        setCampaigns(payload.items);
        setSelectedId(payload.items[0]?.id ?? null);
      })
      .catch((err) => {
        setCampaigns([]);
        setError(err instanceof Error ? err.message : 'Failed to load campaigns.');
      })
      .finally(() => setLoading(false));
  }, [open, person]);

  if (!open || !person) return null;

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedId) {
      setError('Create a campaign first, then add this lead.');
      return;
    }
    setBusy(true);
    setError('');
    setMessage('');
    try {
      await addLeadToCampaign(selectedId, person.id);
      setMessage(`${person.full_name} added to campaign.`);
      onAdded?.();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add to campaign.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="manual-lead-backdrop" role="presentation" onClick={onClose}>
      <div
        className="manual-lead-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-to-campaign-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="manual-lead-header">
          <div>
            <h2 id="add-to-campaign-title">Add to campaign</h2>
            <p>
              Add <strong>{person.full_name}</strong> from your leads into a campaign.
            </p>
          </div>
          <button type="button" className="manual-lead-close" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </div>

        <form className="manual-lead-form" onSubmit={(event) => void handleSubmit(event)}>
          {loading ? (
            <p className="campaign-dialog-hint">Loading campaigns…</p>
          ) : campaigns.length === 0 ? (
            <p className="campaign-dialog-hint">No campaigns yet. Create one under Campaigns, then try again.</p>
          ) : (
            <label>
              Campaign
              <select
                value={selectedId ?? ''}
                onChange={(e) => setSelectedId(Number(e.target.value))}
              >
                {campaigns.map((campaign) => (
                  <option key={campaign.id} value={campaign.id}>
                    {campaign.name} ({campaign.member_count} members · {campaign.status})
                  </option>
                ))}
              </select>
            </label>
          )}

          {error && <p className="error">{error}</p>}
          {message && !error && <p className="people-table-action-message" role="status">{message}</p>}

          <div className="manual-lead-actions">
            <button type="button" className="manual-lead-cancel" onClick={onClose} disabled={busy}>
              Cancel
            </button>
            <button
              type="submit"
              className="manual-lead-submit"
              disabled={busy || loading || campaigns.length === 0}
            >
              <Megaphone size={14} />
              {busy ? 'Adding…' : 'Add'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
