'use client';

import { useEffect, useState } from 'react';
import { Plus, Save, X } from 'lucide-react';
import { createManualLead, updateLead, type DirectoryPerson, type ManualLeadInput } from '@/lib/api';

type ManualLeadFormProps = {
  open: boolean;
  onClose: () => void;
  onSaved: () => void;
  initialPerson?: DirectoryPerson | null;
};

type FormState = {
  full_name: string;
  headline: string;
  company: string;
  location: string;
  email: string;
  phone: string;
};

const emptyForm: FormState = {
  full_name: '',
  headline: '',
  company: '',
  location: '',
  email: '',
  phone: '',
};

export default function ManualLeadForm({ open, onClose, onSaved, initialPerson = null }: ManualLeadFormProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [form, setForm] = useState<FormState>(emptyForm);
  const isEdit = Boolean(initialPerson?.lead_id);

  useEffect(() => {
    if (!open) return;
    setError('');
    if (initialPerson) {
      setForm({
        full_name: initialPerson.full_name ?? '',
        headline: initialPerson.headline ?? '',
        company: initialPerson.current_company ?? '',
        location: initialPerson.location ?? '',
        email: initialPerson.email ?? '',
        phone: initialPerson.phone ?? '',
      });
      return;
    }
    setForm(emptyForm);
  }, [open, initialPerson]);

  if (!open) return null;

  function updateField(field: keyof FormState, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fullName = form.full_name.trim();
    if (!fullName) {
      setError('Full name is required.');
      return;
    }

    const payload: ManualLeadInput = {
      full_name: fullName,
      headline: form.headline.trim() || undefined,
      company: form.company.trim() || undefined,
      location: form.location.trim() || undefined,
      email: form.email.trim() || undefined,
      phone: form.phone.trim() || undefined,
    };

    setBusy(true);
    setError('');
    try {
      if (isEdit && initialPerson?.lead_id) {
        await updateLead(initialPerson.lead_id, payload);
      } else {
        await createManualLead(payload);
      }
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save lead.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="manual-lead-backdrop" role="presentation" onClick={onClose}>
      <section
        className="manual-lead-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="manual-lead-title"
        onClick={(event) => event.stopPropagation()}
      >
        <header className="manual-lead-header">
          <div>
            <div className="page-eyebrow"><span /> {isEdit ? 'EDIT LEAD' : 'NEW LEAD'}</div>
            <h2 id="manual-lead-title">{isEdit ? 'Edit lead' : 'Add lead manually'}</h2>
            <p>{isEdit ? 'Update this lead’s details.' : 'Create a directory person and save them to your leads.'}</p>
          </div>
          <button type="button" className="manual-lead-close" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </header>

        <form className="manual-lead-form" onSubmit={handleSubmit}>
          <label htmlFor="full_name">Full name</label>
          <input
            id="full_name"
            name="full_name"
            type="text"
            placeholder="Jordan Morgan"
            required
            value={form.full_name}
            onChange={(event) => updateField('full_name', event.target.value)}
          />

          <div className="manual-lead-grid">
            <div>
              <label htmlFor="headline">Title</label>
              <input
                id="headline"
                name="headline"
                type="text"
                placeholder="Growth Lead"
                value={form.headline}
                onChange={(event) => updateField('headline', event.target.value)}
              />
            </div>
            <div>
              <label htmlFor="company">Company</label>
              <input
                id="company"
                name="company"
                type="text"
                placeholder="Northstar Labs"
                value={form.company}
                onChange={(event) => updateField('company', event.target.value)}
              />
            </div>
            <div>
              <label htmlFor="location">Location</label>
              <input
                id="location"
                name="location"
                type="text"
                placeholder="San Francisco, CA"
                value={form.location}
                onChange={(event) => updateField('location', event.target.value)}
              />
            </div>
            <div>
              <label htmlFor="phone">Phone</label>
              <input
                id="phone"
                name="phone"
                type="tel"
                placeholder="+1 (415) 555-0138"
                value={form.phone}
                onChange={(event) => updateField('phone', event.target.value)}
              />
            </div>
          </div>

          <label htmlFor="email">Work email</label>
          <input
            id="email"
            name="email"
            type="email"
            placeholder="jordan@company.com"
            value={form.email}
            onChange={(event) => updateField('email', event.target.value)}
          />

          {error && <p className="error" role="alert">{error}</p>}

          <div className="manual-lead-actions">
            <button type="button" className="manual-lead-cancel" onClick={onClose} disabled={busy}>
              Cancel
            </button>
            <button type="submit" className="manual-lead-submit" disabled={busy}>
              {isEdit ? <Save size={14} /> : <Plus size={14} />}
              {busy ? 'Saving…' : isEdit ? 'Save changes' : 'Save lead'}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
