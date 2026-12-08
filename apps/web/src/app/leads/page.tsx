'use client';

import { useState } from 'react';
import Link from 'next/link';
import { Plus } from 'lucide-react';
import AddToCampaignDialog from '@/components/AddToCampaignDialog';
import AppShell from '@/components/AppShell';
import ManualLeadForm from '@/components/ManualLeadForm';
import PeopleDirectoryTable from '@/components/PeopleDirectoryTable';
import { deleteLead, fetchLeads, type DirectoryPerson } from '@/lib/api';

export default function LeadsPage() {
  const [formOpen, setFormOpen] = useState(false);
  const [editingPerson, setEditingPerson] = useState<DirectoryPerson | null>(null);
  const [campaignPerson, setCampaignPerson] = useState<DirectoryPerson | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  function openCreate() {
    setEditingPerson(null);
    setFormOpen(true);
  }

  function openEdit(person: DirectoryPerson) {
    setEditingPerson(person);
    setFormOpen(true);
  }

  function closeForm() {
    setFormOpen(false);
    setEditingPerson(null);
  }

  return (
    <AppShell section="leads" breadcrumb="Leads" contentClassName="app-content workspace-content">
      <div className="workspace-split workspace-split-single">
        <PeopleDirectoryTable
          title="Leads"
          emptyTitle="No leads yet"
          emptyMessage="Add people from the People directory or create one manually."
          emptyActions={
            <>
              <Link href="/workspace" className="people-table-secondary-button">
                Browse people
              </Link>
              <button type="button" className="people-table-primary-button" onClick={openCreate}>
                <Plus size={14} />
                Add lead
              </button>
            </>
          }
          loadRows={fetchLeads}
          reloadKey={reloadKey}
          showLeadActions
          onEditLead={openEdit}
          onAddToCampaign={setCampaignPerson}
          onDeleteLead={async (person) => {
            if (!person.lead_id) throw new Error('Lead id missing.');
            await deleteLead(person.lead_id);
            setReloadKey((value) => value + 1);
          }}
          toolbarActions={
            <button type="button" className="people-table-primary-button" onClick={openCreate}>
              <Plus size={14} />
              Add lead
            </button>
          }
        />
      </div>
      <ManualLeadForm
        open={formOpen}
        initialPerson={editingPerson}
        onClose={closeForm}
        onSaved={() => setReloadKey((value) => value + 1)}
      />
      <AddToCampaignDialog
        open={Boolean(campaignPerson)}
        person={campaignPerson}
        onClose={() => setCampaignPerson(null)}
      />
    </AppShell>
  );
}
