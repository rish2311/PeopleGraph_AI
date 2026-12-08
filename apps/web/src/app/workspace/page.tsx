'use client';

import AppShell from '@/components/AppShell';
import ChatPanel from '@/components/ChatPanel';
import PeopleSearch from '@/components/PeopleSearch';

export default function WorkspacePage() {
  return (
    <AppShell section="people" breadcrumb="People" contentClassName="app-content workspace-content">
      <div className="workspace-split workspace-split-table">
        <PeopleSearch />
        <ChatPanel />
      </div>
    </AppShell>
  );
}
