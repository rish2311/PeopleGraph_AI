'use client';

type StatusStyle = {
  label: string;
  bg: string;
  border: string;
  text: string;
  dot: string;
};

const STATUS_MAP: Record<string, StatusStyle> = {
  queued: { label: 'Queued', bg: 'rgba(148, 163, 184, 0.12)', border: 'rgba(148, 163, 184, 0.28)', text: '#cbd5e1', dot: '#94a3b8' },
  pending: { label: 'Pending', bg: 'rgba(148, 163, 184, 0.12)', border: 'rgba(148, 163, 184, 0.28)', text: '#cbd5e1', dot: '#94a3b8' },
  expanding: { label: 'Expanding', bg: 'rgba(56, 189, 248, 0.12)', border: 'rgba(56, 189, 248, 0.3)', text: '#7dd3fc', dot: '#38bdf8' },
  discovering: { label: 'Discovering', bg: 'rgba(99, 102, 241, 0.14)', border: 'rgba(99, 102, 241, 0.35)', text: '#a5b4fc', dot: '#818cf8' },
  enriching: { label: 'Enriching', bg: 'rgba(168, 85, 247, 0.14)', border: 'rgba(168, 85, 247, 0.35)', text: '#d8b4fe', dot: '#c084fc' },
  finding_contacts: { label: 'Finding Contacts', bg: 'rgba(245, 158, 11, 0.12)', border: 'rgba(245, 158, 11, 0.3)', text: '#fcd34d', dot: '#fbbf24' },
  done: { label: 'Completed', bg: 'rgba(34, 197, 94, 0.12)', border: 'rgba(34, 197, 94, 0.3)', text: '#86efac', dot: '#4ade80' },
  partial: { label: 'Partial', bg: 'rgba(245, 158, 11, 0.12)', border: 'rgba(245, 158, 11, 0.3)', text: '#fcd34d', dot: '#fbbf24' },
  failed: { label: 'Failed', bg: 'rgba(239, 68, 68, 0.12)', border: 'rgba(239, 68, 68, 0.3)', text: '#fca5a5', dot: '#f87171' },
  cancelled: { label: 'Cancelled', bg: 'rgba(100, 116, 139, 0.12)', border: 'rgba(100, 116, 139, 0.28)', text: '#94a3b8', dot: '#64748b' },
};

export const ACTIVE_DISCOVERY_STATUSES = new Set([
  'pending',
  'queued',
  'expanding',
  'discovering',
  'enriching',
  'finding_contacts',
]);

export default function DiscoveryStatusBadge({ status }: { status: string }) {
  const key = (status || 'pending').toLowerCase();
  const style = STATUS_MAP[key] ?? {
    label: status,
    bg: 'rgba(148, 163, 184, 0.12)',
    border: 'rgba(148, 163, 184, 0.28)',
    text: '#cbd5e1',
    dot: '#94a3b8',
  };

  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: '6px',
        padding: '3px 9px',
        borderRadius: '999px',
        fontSize: '0.75rem',
        fontWeight: 500,
        whiteSpace: 'nowrap',
        background: style.bg,
        border: `1px solid ${style.border}`,
        color: style.text,
      }}
    >
      <span
        style={{
          width: '6px',
          height: '6px',
          borderRadius: '999px',
          background: style.dot,
        }}
      />
      {style.label}
    </span>
  );
}
