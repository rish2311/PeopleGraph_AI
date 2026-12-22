'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { ArrowRight, Plus, RefreshCw, Sparkles, X } from 'lucide-react';
import AppShell from '@/components/AppShell';
import DiscoveryStatusBadge, { ACTIVE_DISCOVERY_STATUSES } from '@/components/DiscoveryStatusBadge';
import {
  createLeadgenFromPrompt,
  fetchLeadgenHistory,
  fetchLeadgenProgress,
  type LeadgenCampaign,
  type LeadgenProgress,
} from '@/lib/api';

function campaignDisplayName(c: LeadgenCampaign): string {
  return `${c.industry} — ${c.location}`;
}

export default function DiscoveryCampaignsPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const legacyId = searchParams.get('id');

  const [campaigns, setCampaigns] = useState<LeadgenCampaign[]>([]);
  const [progressMap, setProgressMap] = useState<Record<number, LeadgenProgress>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Modal state for generating a new campaign
  const [modalOpen, setModalOpen] = useState(false);
  const [prompt, setPrompt] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [clarification, setClarification] = useState('');
  const [modalError, setModalError] = useState('');

  // Preserve backward compatibility for /discover?id=<id> links
  useEffect(() => {
    if (legacyId && Number(legacyId) > 0) {
      router.replace(`/discovery-campaigns/${legacyId}`);
    }
  }, [legacyId, router]);

  const loadCampaigns = useCallback(async (showSpinner = false) => {
    if (showSpinner) setLoading(true);
    setError('');
    try {
      const items = await fetchLeadgenHistory();
      setCampaigns(items);

      const entries = await Promise.all(
        items.map(async (c) => {
          try {
            const p = await fetchLeadgenProgress(c.id);
            return [c.id, p] as const;
          } catch {
            return null;
          }
        }),
      );
      const nextMap: Record<number, LeadgenProgress> = {};
      for (const entry of entries) {
        if (entry) nextMap[entry[0]] = entry[1];
      }
      setProgressMap(nextMap);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load discovery campaigns.');
    } finally {
      if (showSpinner) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCampaigns(true);
  }, [loadCampaigns]);

  const hasActiveCampaign = campaigns.some((c) => {
    const st = progressMap[c.id]?.status ?? c.status;
    return ACTIVE_DISCOVERY_STATUSES.has(st);
  });

  // Soft refresh while any campaign is active (and tab is visible)
  useEffect(() => {
    if (!hasActiveCampaign) return;
    const timer = window.setInterval(() => {
    if (document.visibilityState === 'visible') {
      void loadCampaigns(false);
    }
  }, 10000);
  return () => window.clearInterval(timer);
  }, [hasActiveCampaign, loadCampaigns]);

async function handleGenerate(event: React.FormEvent) {
  event.preventDefault();
  if (!prompt.trim() || submitting) return;
  setSubmitting(true);
  setClarification('');
  setModalError('');
  try {
    const res = await createLeadgenFromPrompt({ prompt: prompt.trim() });
    if (res.clarification) {
      setClarification(res.clarification);
      return;
    }
    if (res.campaign) {
      setModalOpen(false);
      setPrompt('');
      router.push(`/discovery-campaigns/${res.campaign.id}`);
    }
  } catch (err) {
    setModalError(err instanceof Error ? err.message : 'Could not create campaign.');
  } finally {
    setSubmitting(false);
  }
}

return (
  <AppShell section="discover" breadcrumb="Discovery Campaigns" contentClassName="app-content workspace-content">
    <div className="workspace-split workspace-split-single" style={{ display: 'grid', gap: '20px', alignContent: 'start' }}>
      {/* Page Header */}
      <header
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '16px',
          flexWrap: 'wrap',
        }}
      >
        <div>
          <h1 style={{ margin: 0, fontSize: '1.5rem', fontWeight: 650, letterSpacing: '-0.02em' }}>
            Discovery Campaigns
          </h1>
          <p style={{ margin: '4px 0 0', fontSize: '0.88rem', opacity: 0.7 }}>
            Create, track, and open lead discovery campaigns across industries and regions.
          </p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <button
            type="button"
            onClick={() => void loadCampaigns(true)}
            aria-label="Refresh campaigns"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '9px 12px',
              borderRadius: '8px',
              border: '1px solid rgba(148, 163, 184, 0.25)',
              background: 'rgba(255,255,255,0.03)',
              color: 'inherit',
              cursor: 'pointer',
              fontSize: '0.85rem',
            }}
          >
            <RefreshCw size={14} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => {
              setClarification('');
              setModalError('');
              setModalOpen(true);
            }}
            className="people-table-primary-button"
            style={{ padding: '9px 16px', fontSize: '0.88rem', fontWeight: 600 }}
          >
            <Plus size={15} />
            Generate New Campaign
          </button>
        </div>
      </header>

      {error && <p className="error" style={{ margin: 0 }}>{error}</p>}

      {/* Campaigns Table */}
      <section className="people-table-panel" aria-label="Discovery campaigns list">
        <div className="people-table-toolbar">
          <div className="people-table-title">
            <span className="people-table-kicker">All campaigns</span>
            <strong>{campaigns.length} {campaigns.length === 1 ? 'campaign' : 'campaigns'}</strong>
          </div>
        </div>

        <div className="people-table-scroll">
          <table className="people-table">
            <thead>
              <tr>
                <th>Campaign</th>
                <th>Category & Location</th>
                <th>Status</th>
                <th style={{ textAlign: 'right' }}>Seeds</th>
                <th style={{ textAlign: 'right' }}>Companies</th>
                <th style={{ textAlign: 'right' }}>Leads</th>
                <th>Created</th>
                <th style={{ textAlign: 'right' }}>Results</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={8} style={{ textAlign: 'center', padding: '32px', opacity: 0.65 }}>
                    Loading discovery campaigns…
                  </td>
                </tr>
              ) : campaigns.length === 0 ? (
                <tr>
                  <td colSpan={8} style={{ textAlign: 'center', padding: '40px 24px' }}>
                    <div style={{ display: 'grid', gap: '8px', justifyItems: 'center' }}>
                      <Sparkles size={22} style={{ opacity: 0.55 }} />
                      <strong>No discovery campaigns yet</strong>
                      <span style={{ fontSize: '0.85rem', opacity: 0.7 }}>
                        Click &ldquo;Generate New Campaign&rdquo; to discover companies and decision-makers from a prompt.
                      </span>
                    </div>
                  </td>
                </tr>
              ) : (
                campaigns.map((c) => {
                  const prog = progressMap[c.id];
                  const effectiveStatus = prog?.status ?? c.status;
                  const seedsDone = prog?.stage_counts.seeds_done ?? 0;
                  const seedsTotal = prog?.stage_counts.seeds_total ?? 0;
                  const companiesFound =
                    prog?.stage_counts.companies_found ??
                    Number((c.summary as Record<string, unknown> | null)?.unique_companies ?? 0);
                  const leadsCount = prog?.leads_so_far ?? 0;
                  const href = `/discovery-campaigns/${c.id}`;

                  return (
                    <tr
                      key={c.id}
                      onClick={() => router.push(href)}
                      style={{ cursor: 'pointer' }}
                    >
                      <td>
                        <div style={{ fontWeight: 600 }}>{campaignDisplayName(c)}</div>
                        <div style={{ fontSize: '0.76rem', opacity: 0.6 }}>
                          Campaign #{c.id}{c.role ? ` · ${c.role}` : ''}
                        </div>
                      </td>
                      <td>
                        <div>{c.industry}</div>
                        <div style={{ fontSize: '0.78rem', opacity: 0.68 }}>{c.location}</div>
                      </td>
                      <td>
                        <DiscoveryStatusBadge status={effectiveStatus} />
                      </td>
                      <td style={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                        {seedsTotal > 0 ? `${seedsDone}/${seedsTotal}` : '—'}
                      </td>
                      <td style={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                        {companiesFound}
                      </td>
                      <td style={{ textAlign: 'right', fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>
                        {leadsCount}
                      </td>
                      <td style={{ whiteSpace: 'nowrap', fontSize: '0.82rem', opacity: 0.78 }}>
                        {new Date(c.created_at).toLocaleDateString()}
                      </td>
                      <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                        <Link
                          href={href}
                          onClick={(e) => e.stopPropagation()}
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '4px',
                            fontSize: '0.82rem',
                            fontWeight: 500,
                            color: '#93c5fd',
                            textDecoration: 'none',
                          }}
                        >
                          View Results
                          <ArrowRight size={13} />
                        </Link>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>

    {/* Generate New Campaign Modal */}
    {modalOpen && (
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Generate New Campaign"
        onClick={() => !submitting && setModalOpen(false)}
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
            maxWidth: '560px',
            padding: '22px',
            borderRadius: '14px',
            boxShadow: '0 24px 64px rgba(0, 0, 0, 0.45)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Sparkles size={17} />
              <strong style={{ fontSize: '1.05rem' }}>Generate New Campaign</strong>
            </div>
            <button
              type="button"
              aria-label="Close modal"
              onClick={() => setModalOpen(false)}
              disabled={submitting}
              style={{ background: 'none', border: 'none', color: 'inherit', opacity: 0.7, cursor: 'pointer' }}
            >
              <X size={18} />
            </button>
          </div>

          <form onSubmit={handleGenerate} style={{ display: 'grid', gap: '12px' }}>
            <label style={{ fontSize: '0.84rem', opacity: 0.8 }}>
              Describe the companies and decision-makers you want to discover:
            </label>
            <textarea
              rows={3}
              autoFocus
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder='Example: "Find admission department contacts for engineering colleges in Karnataka"'
              style={{
                width: '100%',
                padding: '11px 12px',
                borderRadius: '8px',
                border: '1px solid rgba(148, 163, 184, 0.28)',
                background: 'rgba(15, 23, 42, 0.45)',
                color: 'inherit',
                font: 'inherit',
                resize: 'vertical',
              }}
            />
            {clarification && (
              <p style={{ color: '#fcd34d', margin: 0, fontSize: '0.86rem' }}>
                {clarification}
              </p>
            )}
            {modalError && (
              <p className="error" style={{ margin: 0 }}>
                {modalError}
              </p>
            )}
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '4px' }}>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                disabled={submitting}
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
                Cancel
              </button>
              <button
                type="submit"
                className="people-table-primary-button"
                disabled={submitting || !prompt.trim()}
              >
                <Sparkles size={14} />
                {submitting ? 'Starting…' : 'Generate leads'}
              </button>
            </div>
          </form>
        </div>
      </div>
    )}
  </AppShell>
);
}
