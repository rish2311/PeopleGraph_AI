'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ArrowLeft, Save } from 'lucide-react';
import {
  createCampaign,
  fetchCampaignDetail,
  updateCampaign,
  type Campaign,
  type CampaignInput,
} from '@/lib/api';

const OBJECTIVES = [
  { value: 'book_demo', label: 'Book a demo' },
  { value: 'generate_leads', label: 'Generate leads' },
  { value: 'reengage_prospects', label: 'Re-engage prospects' },
  { value: 'partnership', label: 'Partnership' },
  { value: 'other', label: 'Other' },
] as const;

const TONE_STYLES = [
  { value: 'professional', label: 'Professional' },
  { value: 'friendly', label: 'Friendly' },
  { value: 'conversational', label: 'Conversational' },
  { value: 'persuasive', label: 'Persuasive' },
] as const;

const EMAIL_LENGTHS = [
  { value: 'short', label: 'Short' },
  { value: 'medium', label: 'Medium' },
  { value: 'long', label: 'Long' },
] as const;

const SENDING_MODES = [
  { value: 'automatic', label: 'Automatic' },
  { value: 'require_approval', label: 'Require approval' },
] as const;

type FormState = {
  name: string;
  description: string;
  objective: string;
  target_audience: string;
  system_prompt: string;
  tone_style: string;
  personalization_instructions: string;
  email_length: string;
  call_to_action: string;
  email_sending_mode: string;
  status: string;
};

const emptyForm: FormState = {
  name: '',
  description: '',
  objective: 'generate_leads',
  target_audience: '',
  system_prompt: '',
  tone_style: 'professional',
  personalization_instructions: '',
  email_length: 'medium',
  call_to_action: '',
  email_sending_mode: 'require_approval',
  status: 'draft',
};

function formFromCampaign(campaign: Campaign): FormState {
  return {
    name: campaign.name ?? '',
    description: campaign.description ?? '',
    objective: campaign.objective ?? 'generate_leads',
    target_audience: campaign.target_audience ?? '',
    system_prompt: campaign.system_prompt ?? '',
    tone_style: campaign.tone_style ?? 'professional',
    personalization_instructions: campaign.personalization_instructions ?? '',
    email_length: campaign.email_length ?? 'medium',
    call_to_action: campaign.call_to_action ?? '',
    email_sending_mode: campaign.email_sending_mode ?? 'require_approval',
    status: campaign.status ?? 'draft',
  };
}

function toPayload(form: FormState): CampaignInput {
  return {
    name: form.name.trim(),
    description: form.description.trim() || undefined,
    objective: form.objective || undefined,
    target_audience: form.target_audience.trim() || undefined,
    system_prompt: form.system_prompt.trim() || undefined,
    tone_style: form.tone_style || undefined,
    personalization_instructions: form.personalization_instructions.trim() || undefined,
    email_length: form.email_length || undefined,
    call_to_action: form.call_to_action.trim() || undefined,
    email_sending_mode: form.email_sending_mode || undefined,
    status: form.status || 'draft',
  };
}

type CampaignFormProps = {
  mode: 'create' | 'edit';
  campaignId?: number;
};

export default function CampaignForm({ mode, campaignId }: CampaignFormProps) {
  const router = useRouter();
  const [form, setForm] = useState<FormState>(emptyForm);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(mode === 'edit');
  const [error, setError] = useState('');

  useEffect(() => {
    if (mode !== 'edit' || !campaignId) return;
    setLoading(true);
    setError('');
    void fetchCampaignDetail(campaignId)
      .then((payload) => setForm(formFromCampaign(payload.campaign)))
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Failed to load campaign.');
      })
      .finally(() => setLoading(false));
  }, [mode, campaignId]);

  function updateField(field: keyof FormState, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.name.trim()) {
      setError('Campaign name is required.');
      return;
    }

    setBusy(true);
    setError('');
    try {
      const payload = toPayload(form);
      if (mode === 'edit' && campaignId) {
        await updateCampaign(campaignId, payload);
        router.push(`/campaigns/${campaignId}`);
      } else {
        const created = await createCampaign(payload);
        router.push(`/campaigns/${created.id}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save campaign.');
      setBusy(false);
    }
  }

  const title = mode === 'edit' ? 'Edit campaign' : 'New campaign';
  const submitLabel = mode === 'edit' ? 'Save changes' : 'Create campaign';

  return (
    <div className="campaign-editor">
      <div className="profile-heading-row">
        <div>
          <Link href="/campaigns" className="campaign-back-link">
            <ArrowLeft size={14} />
            Campaigns
          </Link>
          <h1>{title}</h1>
          <p>
            {mode === 'edit'
              ? 'Update campaign settings, AI behavior, and email configuration.'
              : 'Configure the campaign, then add leads on the next step.'}
          </p>
        </div>
      </div>

      {loading ? (
        <p className="campaign-dialog-hint">Loading campaign…</p>
      ) : (
        <form className="campaign-editor-form" onSubmit={(event) => void handleSubmit(event)}>
          <section className="profile-card campaign-editor-card">
            <div className="campaign-editor-card-body">
              <p className="form-section-label">Basic Information</p>

              <div className="profile-field">
                <label htmlFor="campaign-name">Campaign Name</label>
                <div className="profile-input-wrap">
                  <input
                    id="campaign-name"
                    value={form.name}
                    onChange={(e) => updateField('name', e.target.value)}
                    placeholder="e.g. SaaS Operations Outreach"
                    required
                    autoFocus={mode === 'create'}
                  />
                </div>
              </div>

              <div className="profile-field">
                <label htmlFor="campaign-description">Campaign Description</label>
                <div className="bio-field">
                  <textarea
                    id="campaign-description"
                    rows={3}
                    value={form.description}
                    onChange={(e) => updateField('description', e.target.value)}
                    placeholder="What is this campaign about and why are we running it?"
                  />
                </div>
              </div>

              <div className="profile-fields two-col">
                <div className="profile-field">
                  <label htmlFor="campaign-objective">Campaign Objective</label>
                  <div className="select-wrap">
                    <select
                      id="campaign-objective"
                      value={form.objective}
                      onChange={(e) => updateField('objective', e.target.value)}
                    >
                      {OBJECTIVES.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="profile-field">
                  <label htmlFor="campaign-status">Status</label>
                  <div className="select-wrap">
                    <select
                      id="campaign-status"
                      value={form.status}
                      onChange={(e) => updateField('status', e.target.value)}
                    >
                      <option value="draft">Draft</option>
                      <option value="active">Active</option>
                      <option value="archived">Archived</option>
                    </select>
                  </div>
                </div>
              </div>

              <div className="profile-field">
                <label htmlFor="campaign-audience">Target Audience</label>
                <div className="profile-input-wrap">
                  <input
                    id="campaign-audience"
                    value={form.target_audience}
                    onChange={(e) => updateField('target_audience', e.target.value)}
                    placeholder="Operations managers, SaaS companies, 50–500 employees"
                  />
                </div>
              </div>
            </div>
          </section>

          <section className="profile-card campaign-editor-card">
            <div className="campaign-editor-card-body">
              <p className="form-section-label">AI Configuration</p>

              <div className="profile-field">
                <label htmlFor="campaign-system-prompt">System Prompt</label>
                <div className="bio-field">
                  <textarea
                    id="campaign-system-prompt"
                    rows={5}
                    value={form.system_prompt}
                    onChange={(e) => updateField('system_prompt', e.target.value)}
                    placeholder="Define how the AI should behave, think, research and write."
                  />
                </div>
              </div>

              <div className="profile-field">
                <label htmlFor="campaign-tone">Tone & Style</label>
                <div className="select-wrap">
                  <select
                    id="campaign-tone"
                    value={form.tone_style}
                    onChange={(e) => updateField('tone_style', e.target.value)}
                  >
                    {TONE_STYLES.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="profile-field">
                <label htmlFor="campaign-personalization">Personalization Instructions</label>
                <div className="bio-field">
                  <textarea
                    id="campaign-personalization"
                    rows={4}
                    value={form.personalization_instructions}
                    onChange={(e) => updateField('personalization_instructions', e.target.value)}
                    placeholder="How should the AI personalize emails for each lead?"
                  />
                </div>
              </div>
            </div>
          </section>

          <section className="profile-card campaign-editor-card">
            <div className="campaign-editor-card-body">
              <p className="form-section-label">Email Configuration</p>

              <div className="profile-fields two-col">
                <div className="profile-field">
                  <label htmlFor="campaign-email-length">Email Length</label>
                  <div className="select-wrap">
                    <select
                      id="campaign-email-length"
                      value={form.email_length}
                      onChange={(e) => updateField('email_length', e.target.value)}
                    >
                      {EMAIL_LENGTHS.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="profile-field">
                  <label htmlFor="campaign-sending-mode">Email Sending Mode</label>
                  <div className="select-wrap">
                    <select
                      id="campaign-sending-mode"
                      value={form.email_sending_mode}
                      onChange={(e) => updateField('email_sending_mode', e.target.value)}
                    >
                      {SENDING_MODES.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              </div>

              <div className="profile-field">
                <label htmlFor="campaign-cta">Call to Action</label>
                <div className="profile-input-wrap">
                  <input
                    id="campaign-cta"
                    value={form.call_to_action}
                    onChange={(e) => updateField('call_to_action', e.target.value)}
                    placeholder="What action should the recipient take?"
                  />
                </div>
              </div>
            </div>

            <div className="profile-form-footer">
              <div>
                {error && <p className="error">{error}</p>}
              </div>
              <div className="campaign-editor-actions">
                <Link href={mode === 'edit' && campaignId ? `/campaigns/${campaignId}` : '/campaigns'} className="ghost-button">
                  Cancel
                </Link>
                <button type="submit" className="primary-button" disabled={busy || loading}>
                  <Save size={14} />
                  {busy ? 'Saving…' : submitLabel}
                </button>
              </div>
            </div>
          </section>
        </form>
      )}
    </div>
  );
}
