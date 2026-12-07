'use client';

import { X } from 'lucide-react';
import type { GeneratedCampaignEmail } from '@/lib/api';

type GeneratedEmailDialogProps = {
  open: boolean;
  email: GeneratedCampaignEmail | null;
  onClose: () => void;
};

export default function GeneratedEmailDialog({ open, email, onClose }: GeneratedEmailDialogProps) {
  if (!open || !email) return null;

  return (
    <div className="manual-lead-backdrop" role="presentation" onClick={onClose}>
      <div
        className="manual-lead-dialog campaign-email-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="generated-email-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="manual-lead-header">
          <div>
            <h2 id="generated-email-title">Generated email</h2>
            <p>
              Draft for <strong>{email.full_name}</strong>
            </p>
          </div>
          <button type="button" className="manual-lead-close" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </div>

        <div className="manual-lead-form">
          <label>
            Subject
            <input value={email.email_subject} readOnly />
          </label>
          <label>
            Body
            <textarea className="campaign-email-body" value={email.email_body} readOnly rows={12} />
          </label>
          <div className="manual-lead-actions">
            <button type="button" className="manual-lead-cancel" onClick={onClose}>
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
