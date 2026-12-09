'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { ArrowLeft, Eye, Mail, MoreHorizontal, Pencil, Play, Plus, Search, Send, Trash2 } from 'lucide-react';
import AppShell from '@/components/AppShell';
import AddLeadsToCampaignDialog from '@/components/AddLeadsToCampaignDialog';
import GeneratedEmailDialog from '@/components/GeneratedEmailDialog';
import {
  fetchCampaignDetail,
  fetchCampaignExecution,
  fetchEmailAccounts,
  generateCampaignMemberEmail,
  removeCampaignMember,
  runCampaign,
  sendCampaignEmails,
  sendCampaignMemberEmail,
  updateCampaignMemberEmail,
  type Campaign,
  type CampaignExecution,
  type CampaignMember,
  type GeneratedCampaignEmail,
} from '@/lib/api';

const PENDING_STATUSES = new Set(['queued', 'dispatched', 'researching', 'generating']);

export default function CampaignDetailPage() {
  const params = useParams();
  const router = useRouter();
  const campaignId = Number(params.id);

  const [campaign, setCampaign] = useState<Campaign | null>(null);
  const [members, setMembers] = useState<CampaignMember[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [actionMessage, setActionMessage] = useState('');
  const [draftQuery, setDraftQuery] = useState('');
  const [query, setQuery] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [removingId, setRemovingId] = useState<number | null>(null);
  const [generatingId, setGeneratingId] = useState<number | null>(null);
  const [running, setRunning] = useState(false);
  const [sendingAll, setSendingAll] = useState(false);
  const [savingDraft, setSavingDraft] = useState(false);
  const [sendingOne, setSendingOne] = useState(false);
  const [hasMailbox, setHasMailbox] = useState(false);
  const [previewEmail, setPreviewEmail] = useState<GeneratedCampaignEmail | null>(null);
  const [watchingExecutionId, setWatchingExecutionId] = useState<string | null>(null);
  const [openMenuId, setOpenMenuId] = useState<number | null>(null);
  const menuRootRef = useRef<HTMLDivElement>(null);
  const pollStopRef = useRef(false);

  useEffect(() => {
    if (openMenuId == null) return;

    function handlePointer(event: MouseEvent) {
      if (!menuRootRef.current?.contains(event.target as Node)) setOpenMenuId(null);
    }

    function handleKey(event: KeyboardEvent) {
      if (event.key === 'Escape') setOpenMenuId(null);
    }

    document.addEventListener('mousedown', handlePointer);
    document.addEventListener('keydown', handleKey);
    return () => {
      document.removeEventListener('mousedown', handlePointer);
      document.removeEventListener('keydown', handleKey);
    };
  }, [openMenuId]);

  useEffect(() => {
    if (!Number.isFinite(campaignId) || campaignId < 1) {
      setError('Invalid campaign.');
      return;
    }
    setBusy(true);
    setError('');
    void fetchCampaignDetail(campaignId, query)
      .then((payload) => {
        setCampaign(payload.campaign);
        setMembers(payload.members);
      })
      .catch((err) => {
        setCampaign(null);
        setMembers([]);
        setError(err instanceof Error ? err.message : 'Failed to load campaign.');
      })
      .finally(() => setBusy(false));
  }, [campaignId, query, reloadKey]);

  useEffect(() => {
    pollStopRef.current = false;
    return () => {
      pollStopRef.current = true;
    };
  }, []);

  useEffect(() => {
    void fetchEmailAccounts()
      .then((payload) => setHasMailbox(payload.total > 0))
      .catch(() => setHasMailbox(false));
  }, [reloadKey]);

  const existingPersonIds = useMemo(() => new Set(members.map((m) => m.id)), [members]);
  const draftCount = useMemo(
    () => members.filter((m) => Boolean(m.email_subject && m.email_body)).length,
    [members],
  );

  function previewFromMember(member: CampaignMember): GeneratedCampaignEmail | null {
    if (!member.email_subject || !member.email_body) return null;
    return {
      member_id: member.member_id,
      person_id: member.id,
      full_name: member.full_name,
      email_subject: member.email_subject,
      email_body: member.email_body,
      email_status: member.email_status ?? 'draft',
      email_generated_at: member.email_generated_at ?? null,
      email_send_error: member.email_send_error ?? null,
      execution_id: member.latest_execution_id ?? null,
    };
  }

  function previewFromExecution(
    execution: CampaignExecution,
    member: CampaignMember,
  ): GeneratedCampaignEmail | null {
    if (!execution.email_subject || !execution.email_body) return null;
    return {
      member_id: execution.member_id,
      person_id: execution.person_id,
      full_name: member.full_name,
      email_subject: execution.email_subject,
      email_body: execution.email_body,
      email_status: execution.status,
      email_generated_at: execution.completed_at,
      email_send_error: member.email_send_error ?? null,
      execution_id: execution.id,
    };
  }

  function shortenSendError(message: string | null | undefined): string {
    if (!message) return '';
    const compact = message.replace(/\s+/g, ' ').trim();
    return compact.length > 120 ? `${compact.slice(0, 117)}…` : compact;
  }

  async function waitForDraft(
    member: CampaignMember,
    executionId: string,
  ): Promise<CampaignExecution | null> {
    setWatchingExecutionId(executionId);
    const started = Date.now();
    const timeoutMs = 90_000;
    try {
      while (!pollStopRef.current && Date.now() - started < timeoutMs) {
        await new Promise((resolve) => setTimeout(resolve, 2000));
        if (pollStopRef.current) return null;
        const execution = await fetchCampaignExecution(campaignId, executionId);
        if (execution.status === 'draft_generated' && execution.email_subject && execution.email_body) {
          return execution;
        }
        if (execution.status === 'failed') {
          throw new Error(execution.error_message || 'Email generation failed.');
        }
      }
      // Final refresh of campaign rows even if still pending.
      setReloadKey((value) => value + 1);
      return null;
    } finally {
      setWatchingExecutionId(null);
    }
  }

  async function handleRemove(member: CampaignMember) {
    if (!window.confirm(`Remove ${member.full_name} from this campaign?`)) return;
    setRemovingId(member.member_id);
    setError('');
    try {
      await removeCampaignMember(campaignId, member.member_id);
      setReloadKey((value) => value + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not remove member.');
    } finally {
      setRemovingId(null);
    }
  }

  function canRegenerate(member: CampaignMember): boolean {
    const status = (member.email_status || '').toLowerCase();
    return Boolean(
      member.email_subject ||
        member.latest_execution_id ||
        (status && status !== 'pending'),
    );
  }

  function hasDraft(member: CampaignMember): boolean {
    return Boolean(member.email_subject && member.email_body);
  }

  async function handleGenerateEmail(member: CampaignMember) {
    const regenerating = canRegenerate(member);
    setGeneratingId(member.member_id);
    setError('');
    setActionMessage('');
    try {
      const execution = await generateCampaignMemberEmail(
        campaignId,
        member.member_id,
        regenerating,
      );
      setMembers((current) =>
        current.map((item) =>
          item.member_id === member.member_id
            ? {
                ...item,
                email_status: execution.status,
                latest_execution_id: execution.id,
              }
            : item,
        ),
      );

      let finalExecution = execution;
      if (
        PENDING_STATUSES.has(execution.status) ||
        !(execution.email_subject && execution.email_body)
      ) {
        setActionMessage(
          regenerating
            ? `Regenerating email for ${member.full_name}…`
            : `Generating email for ${member.full_name}…`,
        );
        const completed = await waitForDraft(member, execution.id);
        if (!completed) {
          setActionMessage(
            `Still waiting for n8n for ${member.full_name}. Click refresh or View email once the draft status appears.`,
          );
          setReloadKey((value) => value + 1);
          return;
        }
        finalExecution = completed;
      }

      if (finalExecution.status === 'failed') {
        setError(finalExecution.error_message || `Generation failed for ${member.full_name}.`);
        setReloadKey((value) => value + 1);
        return;
      }

      const preview = previewFromExecution(finalExecution, member);
      setMembers((current) =>
        current.map((item) =>
          item.member_id === member.member_id
            ? {
                ...item,
                email_subject: finalExecution.email_subject,
                email_body: finalExecution.email_body,
                email_status: 'draft',
                email_generated_at: finalExecution.completed_at,
                latest_execution_id: finalExecution.id,
              }
            : item,
        ),
      );
      if (preview) {
        setPreviewEmail(preview);
        setActionMessage(
          regenerating
            ? `Email regenerated for ${member.full_name}.`
            : `Email drafted for ${member.full_name}.`,
        );
      } else {
        setReloadKey((value) => value + 1);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not generate email.');
      setReloadKey((value) => value + 1);
    } finally {
      setGeneratingId(null);
    }
  }

  async function handleRunCampaign() {
    if (!campaign) return;
    if (members.length === 0) {
      setError('Add at least one lead before running the campaign.');
      return;
    }
    if (!window.confirm(`Queue outreach generation for all ${members.length} leads in “${campaign.name}”?`)) {
      return;
    }
    setRunning(true);
    setError('');
    setActionMessage('');
    try {
      const result = await runCampaign(campaignId);
      setCampaign((current) => (current ? { ...current, status: result.status } : current));
      setActionMessage(`${result.message} Drafts will appear in the table as n8n callbacks arrive.`);
      setReloadKey((value) => value + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not run campaign.');
    } finally {
      setRunning(false);
    }
  }

  function openExistingEmail(member: CampaignMember) {
    const preview = previewFromMember(member);
    if (!preview) {
      setError('No draft is available for this lead yet.');
      return;
    }
    setPreviewEmail(preview);
  }

  async function handleSaveDraft(draft: { email_subject: string; email_body: string }) {
    if (!previewEmail) return;
    setSavingDraft(true);
    setError('');
    try {
      const updated = await updateCampaignMemberEmail(campaignId, previewEmail.member_id, draft);
      setMembers((current) =>
        current.map((item) =>
          item.member_id === updated.member_id
            ? {
                ...item,
                email_subject: updated.email_subject,
                email_body: updated.email_body,
                email_status: updated.email_status,
                email_generated_at: updated.email_generated_at,
                email_send_error: updated.email_send_error,
              }
            : item,
        ),
      );
      setPreviewEmail({
        ...previewEmail,
        email_subject: draft.email_subject,
        email_body: draft.email_body,
        email_status: updated.email_status || previewEmail.email_status,
      });
      setActionMessage(`Draft saved for ${previewEmail.full_name}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save draft.');
    } finally {
      setSavingDraft(false);
    }
  }

  async function handleSendOne(draft: { email_subject: string; email_body: string }) {
    if (!previewEmail) return;
    if (!hasMailbox) {
      setError('Connect Gmail or Outlook in Settings before sending.');
      return;
    }
    setSendingOne(true);
    setError('');
    try {
      const dirty =
        draft.email_subject !== previewEmail.email_subject ||
        draft.email_body !== previewEmail.email_body;
      if (dirty) {
        await updateCampaignMemberEmail(campaignId, previewEmail.member_id, draft);
      }
      const result = await sendCampaignMemberEmail(campaignId, previewEmail.member_id, {
        force: previewEmail.email_status === 'sent',
      });
      if (result.status === 'sent') {
        setActionMessage(`Sent email to ${result.full_name}.`);
        setPreviewEmail(null);
      } else if (result.status === 'skipped') {
        const message = result.error || `Skipped ${result.full_name}.`;
        setError(message);
        setPreviewEmail({
          ...previewEmail,
          email_subject: draft.email_subject,
          email_body: draft.email_body,
          email_send_error: message,
        });
      } else {
        const message = result.error || `Failed to send to ${result.full_name}.`;
        setError(message);
        setPreviewEmail({
          ...previewEmail,
          email_subject: draft.email_subject,
          email_body: draft.email_body,
          email_status: result.email_status || 'send_failed',
          email_send_error: message,
        });
      }
      setReloadKey((value) => value + 1);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Could not send email.';
      setError(message);
      setPreviewEmail({
        ...previewEmail,
        email_subject: draft.email_subject,
        email_body: draft.email_body,
        email_send_error: message,
      });
    } finally {
      setSendingOne(false);
    }
  }

  async function handleSendAllDrafts() {
    if (!campaign) return;
    if (!hasMailbox) {
      setError('Connect Gmail or Outlook in Settings before sending.');
      return;
    }
    if (draftCount === 0) {
      setError('No drafts to send. Generate emails first.');
      return;
    }
    if (
      !window.confirm(
        `Send ${draftCount} draft${draftCount === 1 ? '' : 's'} from your connected mailbox? Already-sent leads will be skipped.`,
      )
    ) {
      return;
    }
    setSendingAll(true);
    setError('');
    setActionMessage('');
    try {
      const result = await sendCampaignEmails(campaignId);
      setActionMessage(result.message);
      if (result.failed_count > 0) {
        const firstFailure = result.results.find((item) => item.status === 'failed');
        if (firstFailure?.error) setError(firstFailure.error);
      }
      setReloadKey((value) => value + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not send campaign emails.');
    } finally {
      setSendingAll(false);
    }
  }

  return (
    <AppShell
      section="campaigns"
      breadcrumb={campaign?.name ?? 'Campaign'}
      contentClassName="app-content workspace-content"
    >
      <div className="workspace-split workspace-split-single">
        <section className="people-table-panel" aria-label="Campaign members">
          <div className="people-table-toolbar">
            <div className="people-table-title">
              <Link href="/campaigns" className="campaign-back-link">
                <ArrowLeft size={14} />
                Campaigns
              </Link>
              <strong>{campaign?.name ?? 'Campaign'}</strong>
              {campaign && (
                <span className={`campaign-status campaign-status-${campaign.status}`}>
                  {campaign.status}
                </span>
              )}
            </div>
            <div className="people-table-toolbar-actions">
              {campaign && (
                <Link
                  href={`/campaigns/${campaign.id}/edit`}
                  className="people-table-icon-button"
                  aria-label="Edit campaign"
                  title="Edit campaign"
                >
                  <Pencil size={13} />
                </Link>
              )}
              <button
                type="button"
                className="people-table-secondary-button"
                onClick={() => setReloadKey((value) => value + 1)}
                disabled={busy}
              >
                Refresh
              </button>
              <button
                type="button"
                className="people-table-secondary-button"
                onClick={() => void handleRunCampaign()}
                disabled={!campaign || running || members.length === 0}
              >
                <Play size={14} />
                {running ? 'Running…' : 'Run campaign'}
              </button>
              <button
                type="button"
                className="people-table-secondary-button"
                onClick={() => void handleSendAllDrafts()}
                disabled={!campaign || sendingAll || draftCount === 0 || !hasMailbox}
                title={
                  hasMailbox
                    ? 'Send all drafts from your connected mailbox'
                    : 'Connect Gmail or Outlook in Settings first'
                }
              >
                <Send size={14} />
                {sendingAll ? 'Sending…' : 'Send all drafts'}
              </button>
              <button
                type="button"
                className="people-table-primary-button"
                onClick={() => setPickerOpen(true)}
                disabled={!campaign}
              >
                <Plus size={14} />
                Add from leads
              </button>
              <form
                className="people-table-search"
                onSubmit={(event) => {
                  event.preventDefault();
                  setQuery(draftQuery.trim());
                }}
              >
                <Search size={15} aria-hidden="true" />
                <input
                  aria-label="Search members"
                  placeholder="Search"
                  value={draftQuery}
                  onChange={(e) => setDraftQuery(e.target.value)}
                />
              </form>
            </div>
          </div>

          {campaign?.description && (
            <p className="campaign-detail-description">{campaign.description}</p>
          )}
          {error && <p className="error people-table-error">{error}</p>}
          {actionMessage && !error && (
            <p className="people-table-action-message" role="status">
              {actionMessage}
              {watchingExecutionId ? ' Waiting for n8n…' : ''}
            </p>
          )}

          <div className="people-table-scroll">
            <table className="people-table campaign-members-table">
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Title</th>
                  <th scope="col">Company</th>
                  <th scope="col">Email</th>
                  <th scope="col">Draft</th>
                  <th scope="col">Status</th>
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {members.length === 0 && !busy ? (
                  <tr className="people-table-empty-row">
                    <td colSpan={7}>
                      {error
                        ? 'Unable to load members.'
                        : 'No members yet. Add people from your leads.'}
                    </td>
                  </tr>
                ) : (
                  members.map((member) => (
                    <tr key={member.member_id}>
                      <td>
                        <div className="people-table-name">
                          <span className="people-table-avatar">
                            {member.full_name
                              .split(' ')
                              .map((w) => w[0])
                              .slice(0, 2)
                              .join('')}
                          </span>
                          <span>{member.full_name}</span>
                        </div>
                      </td>
                      <td>{member.headline || '—'}</td>
                      <td>{member.current_company || '—'}</td>
                      <td>{member.email || '—'}</td>
                      <td>
                        {hasDraft(member) ? (
                          <button
                            type="button"
                            className="campaign-draft-link"
                            onClick={() => openExistingEmail(member)}
                            title={member.email_subject ?? 'View draft'}
                          >
                            {member.email_subject}
                          </button>
                        ) : (
                          <span className="campaign-draft-empty">
                            {member.email_status || 'pending'}
                          </span>
                        )}
                      </td>
                      <td>
                        <div className="campaign-member-status">
                          <span
                            className={`campaign-email-status campaign-email-status-${(member.email_status || 'pending').replace(/_/g, '-')}`}
                          >
                            {(member.email_status || 'pending').replace(/_/g, ' ')}
                          </span>
                          {member.email_send_error && (
                            <span
                              className="campaign-send-error"
                              title={member.email_send_error}
                            >
                              {shortenSendError(member.email_send_error)}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="campaign-members-actions">
                        <div className="people-table-row-actions">
                          {hasDraft(member) && (
                            <button
                              type="button"
                              className="people-table-lead-button"
                              aria-label={`View email for ${member.full_name}`}
                              title="View email"
                              onClick={() => openExistingEmail(member)}
                            >
                              <Eye size={13} />
                              View
                            </button>
                          )}
                          <button
                            type="button"
                            className="people-table-lead-button"
                            aria-label={
                              canRegenerate(member)
                                ? `Regenerate email for ${member.full_name}`
                                : `Generate email for ${member.full_name}`
                            }
                            title={canRegenerate(member) ? 'Regenerate email' : 'Generate email'}
                            disabled={generatingId === member.member_id || running}
                            onClick={() => void handleGenerateEmail(member)}
                          >
                            <Mail size={13} />
                            {generatingId === member.member_id
                              ? canRegenerate(member)
                                ? 'Regenerating…'
                                : 'Generating…'
                              : canRegenerate(member)
                                ? 'Regenerate'
                                : 'Generate'}
                          </button>
                          <div
                            className="people-table-row-menu"
                            ref={openMenuId === member.member_id ? menuRootRef : undefined}
                          >
                            <button
                              type="button"
                              className="people-table-icon-button"
                              aria-label={`More actions for ${member.full_name}`}
                              aria-haspopup="menu"
                              aria-expanded={openMenuId === member.member_id}
                              title="More actions"
                              onClick={() =>
                                setOpenMenuId((current) =>
                                  current === member.member_id ? null : member.member_id,
                                )
                              }
                            >
                              <MoreHorizontal size={13} />
                            </button>
                            {openMenuId === member.member_id && (
                              <div
                                className="people-table-row-menu-panel"
                                role="menu"
                                aria-label={`Actions for ${member.full_name}`}
                              >
                                <button
                                  type="button"
                                  role="menuitem"
                                  className="people-table-row-menu-item people-table-row-menu-item-danger"
                                  disabled={removingId === member.member_id}
                                  onClick={() => {
                                    setOpenMenuId(null);
                                    void handleRemove(member);
                                  }}
                                >
                                  <Trash2 size={13} />
                                  {removingId === member.member_id ? 'Removing…' : 'Remove'}
                                </button>
                              </div>
                            )}
                          </div>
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
              {busy
                ? 'Loading…'
                : `${members.length} member${members.length === 1 ? '' : 's'}`}
            </div>
            {error && !campaign && (
              <button type="button" className="manual-lead-cancel" onClick={() => router.push('/campaigns')}>
                Back to campaigns
              </button>
            )}
          </footer>
        </section>
      </div>

      {campaign && (
        <AddLeadsToCampaignDialog
          open={pickerOpen}
          campaignId={campaign.id}
          existingPersonIds={existingPersonIds}
          onClose={() => setPickerOpen(false)}
          onAdded={() => setReloadKey((value) => value + 1)}
        />
      )}

      <GeneratedEmailDialog
        open={Boolean(previewEmail)}
        email={previewEmail}
        saving={savingDraft}
        sending={sendingOne}
        canSend={hasMailbox}
        onClose={() => setPreviewEmail(null)}
        onSave={handleSaveDraft}
        onSend={handleSendOne}
      />
    </AppShell>
  );
}
