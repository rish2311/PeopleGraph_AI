'use client';

import { useEffect, useState } from 'react';
import { Check, Link2, Mail, ShieldCheck, Trash2 } from 'lucide-react';
import AppShell from '@/components/AppShell';
import {
  disconnectEmailAccount,
  fetchEmailAccounts,
  setDefaultEmailAccount,
  startEmailAccountOAuth,
  type EmailAccount,
} from '@/lib/api';

export default function SettingsPage() {
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [accountsError, setAccountsError] = useState('');
  const [accountsMessage, setAccountsMessage] = useState('');
  const [accountsBusy, setAccountsBusy] = useState(false);
  const [connecting, setConnecting] = useState<'google' | 'microsoft' | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const connected = params.get('email_connected');
    const connectError = params.get('email_connect_error');
    if (connected) {
      setAccountsMessage(
        connected === 'google'
          ? 'Gmail connected. You can send campaign emails from this mailbox.'
          : 'Outlook connected. You can send campaign emails from this mailbox.',
      );
    }
    if (connectError) {
      setAccountsError(connectError);
    }
  }, []);

  async function loadAccounts() {
    setAccountsBusy(true);
    try {
      const payload = await fetchEmailAccounts();
      setAccounts(payload.items);
      setAccountsError('');
    } catch (err) {
      setAccounts([]);
      setAccountsError(err instanceof Error ? err.message : 'Could not load connected mailboxes.');
    } finally {
      setAccountsBusy(false);
    }
  }

  useEffect(() => {
    void loadAccounts();
  }, []);

  async function handleConnect(provider: 'google' | 'microsoft') {
    setConnecting(provider);
    setAccountsError('');
    setAccountsMessage('');
    try {
      const url = await startEmailAccountOAuth(provider);
      window.location.href = url;
    } catch (err) {
      setAccountsError(err instanceof Error ? err.message : `Could not start ${provider} connect.`);
      setConnecting(null);
    }
  }

  async function handleSetDefault(accountId: number) {
    setAccountsBusy(true);
    setAccountsError('');
    try {
      await setDefaultEmailAccount(accountId);
      await loadAccounts();
      setAccountsMessage('Default send mailbox updated.');
    } catch (err) {
      setAccountsError(err instanceof Error ? err.message : 'Could not update default mailbox.');
      setAccountsBusy(false);
    }
  }

  async function handleDisconnect(account: EmailAccount) {
    if (!window.confirm(`Disconnect ${account.email_address}?`)) return;
    setAccountsBusy(true);
    setAccountsError('');
    try {
      await disconnectEmailAccount(account.id);
      await loadAccounts();
      setAccountsMessage(`Disconnected ${account.email_address}.`);
    } catch (err) {
      setAccountsError(err instanceof Error ? err.message : 'Could not disconnect mailbox.');
      setAccountsBusy(false);
    }
  }

  return (
    <AppShell section="settings" breadcrumb="Settings">
      <div className="profile-heading-row">
        <div>
          <div className="page-eyebrow"><span /> ACCOUNT SETTINGS</div>
          <h1>Settings</h1>
          <p>Manage mailbox connections and account preferences.</p>
        </div>
      </div>

      <section className="profile-card connected-email-card" aria-labelledby="connected-email-title">
        <div className="card-heading">
          <div>
            <h2 id="connected-email-title">Connected email</h2>
            <p>Send campaign drafts from your own Gmail or Outlook mailbox.</p>
          </div>
          <span className="card-icon"><Link2 size={17} /></span>
        </div>

        {accountsError && <p className="error connected-email-status">{accountsError}</p>}
        {accountsMessage && !accountsError && (
          <p className="save-message connected-email-status" role="status">
            <Check size={14} />
            {accountsMessage}
          </p>
        )}

        {accountsBusy && accounts.length === 0 ? (
          <p className="connected-email-empty">Loading mailboxes…</p>
        ) : accounts.length === 0 ? (
          <div className="connected-email-empty-state">
            <p>No mailbox connected yet. Connect Gmail or Outlook to send from your own address.</p>
            <div className="form-actions connected-email-actions">
              <button
                type="button"
                className="save-button"
                onClick={() => void handleConnect('google')}
                disabled={Boolean(connecting)}
              >
                {connecting === 'google' ? 'Redirecting…' : 'Connect Gmail'}
              </button>
              <button
                type="button"
                className="discard-button"
                onClick={() => void handleConnect('microsoft')}
                disabled={Boolean(connecting)}
              >
                {connecting === 'microsoft' ? 'Redirecting…' : 'Connect Outlook'}
              </button>
            </div>
          </div>
        ) : (
          <>
            <ul className="connected-email-list">
              {accounts.map((account) => (
                <li key={account.id} className="connected-email-item">
                  <div className="connected-email-item-main">
                    <span className="connected-email-provider" aria-hidden="true">
                      <Mail size={14} />
                    </span>
                    <div className="connected-email-copy">
                      <strong>{account.email_address}</strong>
                      <span>
                        {account.provider === 'google' ? 'Gmail' : 'Outlook'}
                        {account.is_default ? ' · Default' : ''}
                        {account.display_name ? ` · ${account.display_name}` : ''}
                      </span>
                    </div>
                  </div>
                  <div className="form-actions connected-email-item-actions">
                    {!account.is_default && (
                      <button
                        type="button"
                        className="discard-button"
                        disabled={accountsBusy}
                        onClick={() => void handleSetDefault(account.id)}
                      >
                        Set default
                      </button>
                    )}
                    <button
                      type="button"
                      className="discard-button connected-email-disconnect"
                      disabled={accountsBusy}
                      onClick={() => void handleDisconnect(account)}
                    >
                      <Trash2 size={13} />
                      Disconnect
                    </button>
                  </div>
                </li>
              ))}
            </ul>

            {(!accounts.some((account) => account.provider === 'google') ||
              !accounts.some((account) => account.provider === 'microsoft')) && (
              <div className="connected-email-add">
                <p>Add another mailbox</p>
                <div className="form-actions connected-email-actions">
                  {!accounts.some((account) => account.provider === 'google') && (
                    <button
                      type="button"
                      className="discard-button"
                      onClick={() => void handleConnect('google')}
                      disabled={Boolean(connecting) || accountsBusy}
                    >
                      {connecting === 'google' ? 'Redirecting…' : 'Connect Gmail'}
                    </button>
                  )}
                  {!accounts.some((account) => account.provider === 'microsoft') && (
                    <button
                      type="button"
                      className="discard-button"
                      onClick={() => void handleConnect('microsoft')}
                      disabled={Boolean(connecting) || accountsBusy}
                    >
                      {connecting === 'microsoft' ? 'Redirecting…' : 'Connect Outlook'}
                    </button>
                  )}
                </div>
              </div>
            )}
          </>
        )}
      </section>

      <footer className="profile-footer">
        <span>PeopleGraph AI <span className="footer-dot">·</span> Settings</span>
        <a href="#security"><ShieldCheck size={13} /> Security &amp; privacy</a>
      </footer>
    </AppShell>
  );
}
