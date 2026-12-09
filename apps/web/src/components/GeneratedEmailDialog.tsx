'use client';

import { useEffect, useState } from 'react';
import { Send, X } from 'lucide-react';
import type { GeneratedCampaignEmail } from '@/lib/api';

type GeneratedEmailDialogProps = {
  open: boolean;
  email: GeneratedCampaignEmail | null;
  saving?: boolean;
  sending?: boolean;
  canSend?: boolean;
  onClose: () => void;
  onSave: (draft: { email_subject: string; email_body: string }) => Promise<void> | void;
  onSend?: (draft: { email_subject: string; email_body: string }) => Promise<void> | void;
};

export default function GeneratedEmailDialog({
  open,
  email,
  saving = false,
  sending = false,
  canSend = false,
  onClose,
  onSave,
  onSend,
}: GeneratedEmailDialogProps) {
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [localError, setLocalError] = useState('');

  useEffect(() => {
    if (!email) return;
    setSubject(email.email_subject);
    setBody(email.email_body);
    setLocalError('');
  }, [email?.member_id, email?.email_subject, email?.email_body]);

  if (!open || !email) return null;

  const busy = saving || sending;
  const dirty = subject !== email.email_subject || body !== email.email_body;
  const sendError = email.email_send_error?.trim() || '';

  async function handleSave() {
    if (!subject.trim() || !body.trim()) {
      setLocalError('Subject and body are required.');
      return;
    }
    setLocalError('');
    await onSave({ email_subject: subject.trim(), email_body: body.trim() });
  }

  async function handleSend() {
    if (!onSend) return;
    if (!subject.trim() || !body.trim()) {
      setLocalError('Subject and body are required.');
      return;
    }
    setLocalError('');
    await onSend({ email_subject: subject.trim(), email_body: body.trim() });
  }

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
            <h2 id="generated-email-title">Campaign email</h2>
            <p>
              Draft for <strong>{email.full_name}</strong>
              {email.email_status ? ` · ${email.email_status.replace(/_/g, ' ')}` : ''}
            </p>
          </div>
          <button type="button" className="manual-lead-close" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </div>

        <div className="manual-lead-form">
          <label>
            Subject
            <textarea
              className="campaign-email-subject"
              value={subject}
              onChange={(event) => setSubject(event.target.value)}
              rows={3}
              disabled={busy}
            />
          </label>
          <label>
            Body
            <textarea
              className="campaign-email-body"
              value={body}
              onChange={(event) => setBody(event.target.value)}
              rows={12}
              disabled={busy}
            />
          </label>
          {localError && <p className="error">{localError}</p>}
          {sendError && !localError && (
            <p className="error campaign-email-send-error" role="alert">
              {sendError}
            </p>
          )}
          <div className="manual-lead-actions">
            <button type="button" className="manual-lead-cancel" onClick={onClose} disabled={busy}>
              Close
            </button>
            <button
              type="button"
              className="manual-lead-cancel"
              onClick={() => void handleSave()}
              disabled={busy || !dirty}
            >
              {saving ? 'Saving…' : 'Save draft'}
            </button>
            {onSend && (
              <button
                type="button"
                className="manual-lead-submit"
                onClick={() => void handleSend()}
                disabled={busy || !canSend}
                title={canSend ? 'Send from your connected mailbox' : 'Connect a mailbox in Settings first'}
              >
                <Send size={14} />
                {sending ? 'Sending…' : 'Send'}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
