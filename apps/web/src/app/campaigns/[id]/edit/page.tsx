'use client';

import { useParams } from 'next/navigation';
import AppShell from '@/components/AppShell';
import CampaignForm from '@/components/CampaignForm';

export default function EditCampaignPage() {
  const params = useParams();
  const campaignId = Number(params.id);

  return (
    <AppShell section="campaigns" breadcrumb="Edit campaign" contentClassName="app-content">
      {Number.isFinite(campaignId) && campaignId > 0 ? (
        <CampaignForm mode="edit" campaignId={campaignId} />
      ) : (
        <p className="error">Invalid campaign.</p>
      )}
    </AppShell>
  );
}
