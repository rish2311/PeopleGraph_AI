'use client';

import AppShell from '@/components/AppShell';
import CampaignForm from '@/components/CampaignForm';

export default function NewCampaignPage() {
  return (
    <AppShell section="campaigns" breadcrumb="New campaign" contentClassName="app-content">
      <CampaignForm mode="create" />
    </AppShell>
  );
}
