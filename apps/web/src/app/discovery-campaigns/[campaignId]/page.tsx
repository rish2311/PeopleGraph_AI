'use client';

import { Fragment, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import {
  ArrowLeft,
  Check,
  ChevronDown,
  ChevronRight,
  Download,
  ExternalLink,
  Search,
  Send,
  StopCircle,
  X,
} from 'lucide-react';
import AppShell from '@/components/AppShell';
import DiscoveryStatusBadge, { ACTIVE_DISCOVERY_STATUSES } from '@/components/DiscoveryStatusBadge';
import {
  bulkReviewLeads,
  cancelLeadgenCampaign,
  downloadCampaignExport,
  fetchCampaignLeads,
  fetchCampaigns,
  fetchLeadgenHistory,
  fetchLeadgenProgress,
  fetchLeadsSummary,
  importDiscoveredToOutreach,
  reviewLead,
  type Campaign,
  type ImportDiscoveredResult,
  type LeadFilters,
  type LeadRow,
  type LeadSummary,
  type LeadgenCampaign,
  type LeadgenProgress,
} from '@/lib/api';

function confidenceMeta(score: number): { label: string; color: string; bg: string } {
  if (score >= 0.75) return { label: 'High', color: '#86efac', bg: 'rgba(34, 197, 94, 0.12)' };
  if (score >= 0.5) return { label: 'Medium', color: '#fcd34d', bg: 'rgba(245, 158, 11, 0.12)' };
  return { label: 'Low', color: '#fca5a5', bg: 'rgba(239, 68, 68, 0.12)' };
}

function sourceLabel(kind: string): string {
  if (kind === 'website') return 'Website';
  if (kind === 'serp_linkedin') return 'LinkedIn snippet';
  if (kind === 'directory') return 'Directory';
  if (kind === 'news') return 'News';
  return kind;
}

export default function CampaignResultsPage() {
  const params = useParams<{ campaignId: string }>();
  const campaignId = Number(params?.campaignId || '0');

  const [campaign, setCampaign] = useState<LeadgenCampaign | null>(null);
  const [progress, setProgress] = useState<LeadgenProgress | null>(null);
  const [summary, setSummary] = useState<LeadSummary | null>(null);
  const [leads, setLeads] = useState<LeadRow[]>([]);
  const [totalLeads, setTotalLeads] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);

  // Send to Outreach modal state
  const [sendModalOpen, setSendModalOpen] = useState(false);
  const [outreachCampaigns, setOutreachCampaigns] = useState<Campaign[]>([]);
  const [targetOutreachId, setTargetOutreachId] = useState<number | ''>('');
  const [onlyApproved, setOnlyApproved] = useState(false);
  const [requireEmail, setRequireEmail] = useState(true);
  const [sendingOutreach, setSendingOutreach] = useState(false);
  const [sendError, setSendError] = useState('');
  const [sendResult, setSendResult] = useState<ImportDiscoveredResult | null>(null);

  const [filters, setFilters] = useState<LeadFilters>({
    status: '',
    contact_type: '',
    q: '',
    sort: 'confidence',
    limit: 50,
    offset: 0,
  });

  const loadMeta = useCallback(async () => {
    if (!campaignId) return;
    try {
      const items = await fetchLeadgenHistory();
      setCampaign(items.find((c) => c.id === campaignId) ?? null);
    } catch {
      // Non-fatal
    }
  }, [campaignId]);

  const loadResults = useCallback(
    async (showSpinner = false) => {
      if (!campaignId) return;
      if (showSpinner) setLoading(true);
      setError('');
      try {
        const [prog, sum, page] = await Promise.all([
          fetchLeadgenProgress(campaignId),
          fetchLeadsSummary(campaignId),
          fetchCampaignLeads(campaignId, filters),
        ]);
        setProgress(prog);
        setSummary(sum);
        setLeads(page.items);
        setTotalLeads(page.total);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load campaign results.');
      } finally {
        if (showSpinner) setLoading(false);
      }
    },
    [campaignId, filters],
  );

  useEffect(() => {
    void loadMeta();
  }, [loadMeta]);

  useEffect(() => {
    void loadResults(true);
  }, [loadResults]);

  const isProgressActive = progress ? ACTIVE_DISCOVERY_STATUSES.has(progress.status) : false;

  // Poll every 5 s while active (and tab is visible)
  useEffect(() => {
    if (!isProgressActive) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        void loadResults(false);
      }
    }, 5000);
    return () => window.clearInterval(timer);
  }, [isProgressActive, loadResults]);

  async function handleCancel() {
    if (!campaignId) return;
    try {
      await cancelLeadgenCampaign(campaignId);
      await loadResults(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not cancel campaign.');
    }
  }

  async function handleReview(leadId: number, status: 'new' | 'approved' | 'rejected') {
    if (!campaignId) return;
    await reviewLead(campaignId, leadId, status);
    await loadResults(false);
  }

  async function handleBulkReview(status: 'approved' | 'rejected') {
    if (!campaignId || selectedIds.length === 0) return;
    await bulkReviewLeads(campaignId, selectedIds, status);
    setSelectedIds([]);
    await loadResults(false);
  }

  async function openSendModal() {
    setSendError('');
    setSendResult(null);
    setSendModalOpen(true);
    try {
      const payload = await fetchCampaigns();
      setOutreachCampaigns(payload.items);
      if (payload.items.length > 0 && targetOutreachId === '') {
        setTargetOutreachId(payload.items[0].id);
      }
    } catch (err) {
      setSendError(err instanceof Error ? err.message : 'Failed to load outreach campaigns.');
    }
  }

  async function handleSendToOutreach(event: React.FormEvent) {
    event.preventDefault();
    if (!targetOutreachId || sendingOutreach) return;
    setSendingOutreach(true);
    setSendError('');
    setSendResult(null);
    try {
      const res = await importDiscoveredToOutreach(Number(targetOutreachId), {
        discovery_campaign_id: campaignId,
        lead_ids: selectedIds.length > 0 ? selectedIds : undefined,
        only_approved: selectedIds.length > 0 ? false : onlyApproved,
        require_email: requireEmail,
      });
      setSendResult(res);
      if (selectedIds.length > 0) setSelectedIds([]);
    } catch (err) {
      setSendError(err instanceof Error ? err.message : 'Failed to send leads to outreach.');
    } finally {
      setSendingOutreach(false);
    }
  }

  const allVisibleSelected =
    leads.length > 0 && leads.every((row) => selectedIds.includes(row.id));

  function toggleSelectAllVisible() {
    if (allVisibleSelected) {
      const visibleSet = new Set(leads.map((r) => r.id));
      setSelectedIds((prev) => prev.filter((id) => !visibleSet.has(id)));
    } else {
      const merged = new Set([...selectedIds, ...leads.map((r) => r.id)]);
      setSelectedIds(Array.from(merged));
    }
  }

  const effectiveStatus = progress?.status ?? campaign?.status ?? 'pending';
  const isRunning = ACTIVE_DISCOVERY_STATUSES.has(effectiveStatus);
  const campaignName = campaign
    ? `${campaign.industry} — ${campaign.location}`
    : `Campaign #${campaignId}`;

  const statsCards = [
    { label: 'Companies discovered', value: progress?.stage_counts.companies_found ?? 0 },
    { label: 'Total leads', value: summary?.leads ?? 0 },
    { label: 'Leads with email', value: summary?.with_email ?? 0 },
    { label: 'Leads with phone', value: summary?.with_phone ?? 0 },
    { label: 'Accepted leads', value: summary?.approved ?? 0 },
  ];

  const seedsPct =
    progress && progress.stage_counts.seeds_total > 0
      ? Math.min(100, Math.round((progress.stage_counts.seeds_done / progress.stage_counts.seeds_total) * 100))
      : 0;

  return (
    <AppShell
      section="discover"
      breadcrumb={`Campaign #${campaignId}`}
      contentClassName="app-content workspace-content"
    >
      <div className="workspace-split workspace-split-single" style={{ display: 'grid', gap: '18px', alignContent: 'start' }}>
        {/* Back Nav & Campaign Header */}
        <section className="people-table-panel" style={{ padding: '20px 22px', display: 'grid', gap: '14px' }}>
          <Link
            href="/discover"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              fontSize: '0.82rem',
              color: '#93c5fd',
              textDecoration: 'none',
              width: 'fit-content',
            }}
          >
            <ArrowLeft size={14} />
            Back to Discovery Campaigns
          </Link>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '16px', flexWrap: 'wrap' }}>
            <div style={{ display: 'grid', gap: '6px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                <h1 style={{ margin: 0, fontSize: '1.35rem', fontWeight: 650, letterSpacing: '-0.02em' }}>
                  {campaignName}
                </h1>
                <DiscoveryStatusBadge status={effectiveStatus} />
              </div>
              {campaign?.prompt && (
                <p style={{ margin: 0, fontSize: '0.86rem', opacity: 0.78 }}>
                  &ldquo;{campaign.prompt}&rdquo;
                </p>
              )}
              {progress && (
                <div style={{ fontSize: '0.82rem', opacity: 0.72 }}>
                  Seeds {progress.stage_counts.seeds_done}/{progress.stage_counts.seeds_total} ·{' '}
                  {progress.stage_counts.companies_accepted} accepted companies ·{' '}
                  {progress.stage_counts.contacts_done}/{progress.stage_counts.contacts_total} contacts processed
                  {progress.error ? ` · ${progress.error}` : ''}
                </div>
              )}
            </div>

            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
              {isRunning && (
                <button
                  type="button"
                  onClick={() => void handleCancel()}
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '6px',
                    padding: '8px 13px',
                    borderRadius: '8px',
                    border: '1px solid rgba(239, 68, 68, 0.35)',
                    background: 'rgba(239, 68, 68, 0.1)',
                    color: '#fca5a5',
                    cursor: 'pointer',
                    fontSize: '0.84rem',
                  }}
                >
                  <StopCircle size={14} /> Cancel
                </button>
              )}
              <button
                type="button"
                disabled={totalLeads === 0}
                onClick={() => void openSendModal()}
                className="people-table-primary-button"
              >
                <Send size={14} />{' '}
                {selectedIds.length > 0
                  ? `Send to Outreach (${selectedIds.length})`
                  : 'Send to Outreach'}
              </button>
              <button
                type="button"
                disabled={totalLeads === 0}
                onClick={() => void downloadCampaignExport(campaignId, 'xlsx', filters)}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '8px 13px',
                  borderRadius: '8px',
                  border: '1px solid rgba(148, 163, 184, 0.28)',
                  background: 'rgba(255,255,255,0.03)',
                  color: 'inherit',
                  cursor: totalLeads === 0 ? 'not-allowed' : 'pointer',
                  opacity: totalLeads === 0 ? 0.45 : 1,
                  fontSize: '0.84rem',
                }}
              >
                <Download size={14} /> Download Excel
              </button>
              <button
                type="button"
                disabled={totalLeads === 0}
                onClick={() => void downloadCampaignExport(campaignId, 'csv', filters)}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '6px',
                  padding: '8px 13px',
                  borderRadius: '8px',
                  border: '1px solid rgba(148, 163, 184, 0.28)',
                  background: 'rgba(255,255,255,0.03)',
                  color: 'inherit',
                  cursor: totalLeads === 0 ? 'not-allowed' : 'pointer',
                  opacity: totalLeads === 0 ? 0.45 : 1,
                  fontSize: '0.84rem',
                }}
              >
                <Download size={14} /> CSV
              </button>
            </div>
          </div>

          {isRunning && progress && (
            <div style={{ height: '4px', borderRadius: '999px', background: 'rgba(148, 163, 184, 0.18)', overflow: 'hidden' }}>
              <div
                style={{
                  height: '100%',
                  width: `${Math.max(4, seedsPct)}%`,
                  background: '#6366f1',
                  transition: 'width 300ms ease',
                }}
              />
            </div>
          )}
        </section>

        {error && <p className="error" style={{ margin: 0 }}>{error}</p>}

        {/* Summary Stat Cards */}
        <section
          aria-label="Campaign statistics"
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))',
            gap: '12px',
          }}
        >
          {statsCards.map((card) => (
            <div
              key={card.label}
              className="people-table-panel"
              style={{ padding: '14px 16px', display: 'grid', gap: '4px' }}
            >
              <span style={{ fontSize: '0.76rem', opacity: 0.65 }}>{card.label}</span>
              <strong style={{ fontSize: '1.45rem', fontWeight: 650, fontVariantNumeric: 'tabular-nums' }}>
                {card.value}
              </strong>
            </div>
          ))}
        </section>

        {/* Leads Table */}
        <section className="people-table-panel" aria-label="Campaign lead results">
          <div className="people-table-toolbar" style={{ flexWrap: 'wrap', gap: '10px' }}>
            <div className="people-table-title">
              <span className="people-table-kicker">Results</span>
              <strong>{totalLeads} {totalLeads === 1 ? 'lead' : 'leads'}</strong>
            </div>
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
              <div className="people-table-search">
                <Search size={14} aria-hidden="true" />
                <input
                  placeholder="Search company or contact"
                  value={filters.q || ''}
                  onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value, offset: 0 }))}
                />
              </div>
              <select
                value={filters.contact_type || ''}
                onChange={(e) => setFilters((f) => ({ ...f, contact_type: e.target.value || undefined, offset: 0 }))}
                aria-label="Filter by lead type"
              >
                <option value="">All types</option>
                <option value="person">Named person</option>
                <option value="company">Company only</option>
              </select>
              <select
                value={filters.status || ''}
                onChange={(e) => setFilters((f) => ({ ...f, status: e.target.value || undefined, offset: 0 }))}
                aria-label="Filter by review status"
              >
                <option value="">All review</option>
                <option value="new">New</option>
                <option value="approved">Approved</option>
                <option value="rejected">Rejected</option>
              </select>
              <select
                value={filters.sort || 'confidence'}
                onChange={(e) => setFilters((f) => ({ ...f, sort: e.target.value }))}
                aria-label="Sort leads"
              >
                <option value="confidence">Sort: Confidence</option>
                <option value="role_score">Sort: Role match</option>
                <option value="company">Sort: Company</option>
              </select>
              {selectedIds.length > 0 && (
                <>
                  <button
                    type="button"
                    onClick={() => void openSendModal()}
                    className="people-table-primary-button"
                  >
                    <Send size={13} /> Send to Outreach ({selectedIds.length})
                  </button>
                  <button type="button" onClick={() => void handleBulkReview('approved')} className="people-table-primary-button">
                    Approve ({selectedIds.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleBulkReview('rejected')}
                    style={{
                      padding: '6px 10px',
                      borderRadius: '6px',
                      border: '1px solid rgba(239, 68, 68, 0.35)',
                      background: 'rgba(239, 68, 68, 0.1)',
                      color: '#fca5a5',
                      cursor: 'pointer',
                      fontSize: '0.8rem',
                    }}
                  >
                    Reject ({selectedIds.length})
                  </button>
                </>
              )}
            </div>
          </div>

          <div className="people-table-scroll">
            <table className="people-table">
              <thead>
                <tr>
                  <th style={{ width: 32 }}>
                    <input
                      type="checkbox"
                      aria-label="Select all visible leads"
                      checked={allVisibleSelected}
                      onChange={toggleSelectAllVisible}
                    />
                  </th>
                  <th>Company</th>
                  <th>Contact</th>
                  <th>Title</th>
                  <th>Email</th>
                  <th>Phone</th>
                  <th>Confidence</th>
                  <th>Source</th>
                  <th>Review</th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr>
                    <td colSpan={9} style={{ textAlign: 'center', padding: '28px', opacity: 0.65 }}>
                      Loading leads…
                    </td>
                  </tr>
                ) : leads.length === 0 ? (
                  <tr>
                    <td colSpan={9} style={{ textAlign: 'center', padding: '32px', opacity: 0.7 }}>
                      {isRunning
                        ? 'Discovering companies and contacts — leads will appear here automatically…'
                        : 'No leads match the current filters.'}
                    </td>
                  </tr>
                ) : (
                  leads.map((row) => {
                    const conf = confidenceMeta(row.confidence);
                    const isExpanded = expandedId === row.id;
                    return (
                      <Fragment key={row.id}>
                        <tr>
                          <td>
                            <input
                              type="checkbox"
                              checked={selectedIds.includes(row.id)}
                              onChange={(e) =>
                                setSelectedIds((prev) =>
                                  e.target.checked ? [...prev, row.id] : prev.filter((id) => id !== row.id),
                                )
                              }
                            />
                          </td>
                          <td>
                            <button
                              type="button"
                              onClick={() => setExpandedId(isExpanded ? null : row.id)}
                              style={{
                                background: 'none',
                                border: 'none',
                                color: 'inherit',
                                cursor: 'pointer',
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '4px',
                                fontWeight: 600,
                                padding: 0,
                              }}
                            >
                              {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                              {row.company.name}
                            </button>
                            {row.company.domain && (
                              <div style={{ fontSize: '0.76rem', opacity: 0.65, paddingLeft: '18px' }}>
                                {row.company.domain}
                              </div>
                            )}
                          </td>
                          <td>
                            {row.contact.contact_type === 'company' ? (
                              <span
                                style={{
                                  fontSize: '0.76rem',
                                  padding: '2px 7px',
                                  borderRadius: '4px',
                                  background: 'rgba(148, 163, 184, 0.14)',
                                  color: '#cbd5e1',
                                }}
                              >
                                Company contact only
                              </span>
                            ) : (
                              row.contact.name
                            )}
                          </td>
                          <td style={{ opacity: 0.88 }}>{row.contact.title || '—'}</td>
                          <td>
                            {row.contact.email || '—'}
                            {row.contact.email_type === 'inferred' && (
                              <span style={{ marginLeft: 5, fontSize: '0.7rem', opacity: 0.65 }}>inferred</span>
                            )}
                            {row.contact.email_mx_ok === false && (
                              <span style={{ marginLeft: 5, fontSize: '0.7rem', color: '#fca5a5' }}>no MX</span>
                            )}
                          </td>
                          <td style={{ whiteSpace: 'nowrap' }}>{row.contact.phone || '—'}</td>
                          <td>
                            <span
                              title={`${Math.round(row.confidence * 100)}%`}
                              style={{
                                padding: '2px 8px',
                                borderRadius: '999px',
                                fontSize: '0.74rem',
                                fontWeight: 600,
                                color: conf.color,
                                background: conf.bg,
                              }}
                            >
                              {conf.label}
                            </span>
                          </td>
                          <td style={{ fontSize: '0.8rem', opacity: 0.8 }}>{sourceLabel(row.source_kind)}</td>
                          <td style={{ whiteSpace: 'nowrap' }}>
                            <button
                              type="button"
                              aria-label="Approve lead"
                              onClick={() => void handleReview(row.id, 'approved')}
                              style={{
                                marginRight: '6px',
                                background: 'none',
                                border: '1px solid rgba(148, 163, 184, 0.25)',
                                borderRadius: '6px',
                                padding: '4px',
                                cursor: 'pointer',
                                color: row.review_status === 'approved' ? '#4ade80' : 'inherit',
                                opacity: row.review_status === 'approved' ? 1 : 0.65,
                              }}
                            >
                              <Check size={13} />
                            </button>
                            <button
                              type="button"
                              aria-label="Reject lead"
                              onClick={() => void handleReview(row.id, 'rejected')}
                              style={{
                                background: 'none',
                                border: '1px solid rgba(148, 163, 184, 0.25)',
                                borderRadius: '6px',
                                padding: '4px',
                                cursor: 'pointer',
                                color: row.review_status === 'rejected' ? '#f87171' : 'inherit',
                                opacity: row.review_status === 'rejected' ? 1 : 0.65,
                              }}
                            >
                              <X size={13} />
                            </button>
                          </td>
                        </tr>
                        {isExpanded && (
                          <tr>
                            <td colSpan={9} style={{ background: 'rgba(15, 23, 42, 0.35)', padding: '12px 22px', fontSize: '0.84rem' }}>
                              <div><strong>Evidence:</strong> {row.evidence_snippet || '—'}</div>
                              {row.company.summary && (
                                <div style={{ marginTop: 4 }}><strong>Company summary:</strong> {row.company.summary}</div>
                              )}
                              <div style={{ marginTop: 6, display: 'flex', gap: 16, flexWrap: 'wrap', opacity: 0.85 }}>
                                {row.source_url && (
                                  <a
                                    href={row.source_url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    style={{ display: 'inline-flex', alignItems: 'center', gap: 4, color: '#93c5fd' }}
                                  >
                                    View Source <ExternalLink size={12} />
                                  </a>
                                )}
                                <span>Fetched: {new Date(row.fetched_at).toLocaleString()}</span>
                              </div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* Send to Outreach Modal */}
      {sendModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Send to Outreach"
          onClick={() => !sendingOutreach && setSendModalOpen(false)}
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(2, 6, 23, 0.72)',
            backdropFilter: 'blur(4px)',
            display: 'grid',
            placeItems: 'center',
            padding: '16px',
            zIndex: 60,
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="people-table-panel"
            style={{
              width: '100%',
              maxWidth: '480px',
              padding: '22px',
              borderRadius: '14px',
              boxShadow: '0 24px 64px rgba(0, 0, 0, 0.45)',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Send size={16} />
                <strong style={{ fontSize: '1.05rem' }}>Send to Outreach Campaign</strong>
              </div>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setSendModalOpen(false)}
                disabled={sendingOutreach}
                style={{ background: 'none', border: 'none', color: 'inherit', opacity: 0.7, cursor: 'pointer' }}
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleSendToOutreach} style={{ display: 'grid', gap: '12px' }}>
              <p style={{ margin: 0, fontSize: '0.84rem', opacity: 0.8 }}>
                {selectedIds.length > 0
                  ? `Importing ${selectedIds.length} selected lead${selectedIds.length === 1 ? '' : 's'} into your outreach campaign.`
                  : 'No rows selected — will import all non-rejected leads from this discovery campaign.'}
              </p>

              <label style={{ display: 'grid', gap: '6px', fontSize: '0.84rem' }}>
                <span>Target Outreach Campaign</span>
                {outreachCampaigns.length === 0 ? (
                  <span style={{ fontSize: '0.82rem', color: '#fcd34d' }}>
                    No outreach campaigns found.{' '}
                    <Link href="/campaigns/new" style={{ color: '#93c5fd' }}>Create one first</Link>.
                  </span>
                ) : (
                  <select
                    value={targetOutreachId}
                    onChange={(e) => setTargetOutreachId(Number(e.target.value))}
                    style={{
                      padding: '9px 10px',
                      borderRadius: '8px',
                      border: '1px solid rgba(148, 163, 184, 0.28)',
                      background: 'rgba(15, 23, 42, 0.65)',
                      color: 'inherit',
                      font: 'inherit',
                    }}
                  >
                    {outreachCampaigns.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.status})
                      </option>
                    ))}
                  </select>
                )}
              </label>

              {selectedIds.length === 0 && (
                <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.84rem', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={onlyApproved}
                    onChange={(e) => setOnlyApproved(e.target.checked)}
                  />
                  Import approved leads only
                </label>
              )}

              <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.84rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={requireEmail}
                  onChange={(e) => setRequireEmail(e.target.checked)}
                />
                Require email address (recommended for outreach)
              </label>

              {sendError && <p className="error" style={{ margin: 0 }}>{sendError}</p>}

              {sendResult && (
                <div
                  style={{
                    padding: '10px 12px',
                    borderRadius: '8px',
                    background: 'rgba(34, 197, 94, 0.12)',
                    border: '1px solid rgba(34, 197, 94, 0.3)',
                    color: '#86efac',
                    fontSize: '0.84rem',
                    display: 'grid',
                    gap: '4px',
                  }}
                >
                  <strong>Imported {sendResult.imported} lead{sendResult.imported === 1 ? '' : 's'}</strong>
                  <span style={{ opacity: 0.9 }}>
                    Skipped: {sendResult.skipped_duplicate} duplicate · {sendResult.skipped_no_email} no email · {sendResult.skipped_suppressed} suppressed
                  </span>
                  {targetOutreachId && (
                    <Link
                      href={`/campaigns/${targetOutreachId}`}
                      style={{ color: '#93c5fd', marginTop: '2px', textDecoration: 'underline' }}
                    >
                      Open outreach campaign →
                    </Link>
                  )}
                </div>
              )}

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '4px' }}>
                <button
                  type="button"
                  onClick={() => setSendModalOpen(false)}
                  disabled={sendingOutreach}
                  style={{
                    padding: '8px 14px',
                    borderRadius: '8px',
                    border: '1px solid rgba(148, 163, 184, 0.25)',
                    background: 'transparent',
                    color: 'inherit',
                    cursor: 'pointer',
                    fontSize: '0.85rem',
                  }}
                >
                  Close
                </button>
                <button
                  type="submit"
                  className="people-table-primary-button"
                  disabled={sendingOutreach || !targetOutreachId || outreachCampaigns.length === 0}
                >
                  <Send size={14} />
                  {sendingOutreach ? 'Importing…' : 'Send to Outreach'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AppShell>
  );
}
