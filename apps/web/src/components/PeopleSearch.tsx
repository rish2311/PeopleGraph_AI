'use client';

import { useCallback, useEffect, useState } from 'react';
import PeopleDirectoryTable from '@/components/PeopleDirectoryTable';
import { addPersonToLeads, fetchLeadPersonIds, fetchPeople, type DirectoryPerson } from '@/lib/api';

export default function PeopleSearch() {
  const [leadIds, setLeadIds] = useState<Set<number>>(new Set());
  const [addingPersonId, setAddingPersonId] = useState<number | null>(null);

  const refreshLeadIds = useCallback(async () => {
    try {
      const ids = await fetchLeadPersonIds();
      setLeadIds(new Set(ids));
    } catch {
      // Keep the directory usable even if lead ids fail to load.
    }
  }, []);

  useEffect(() => {
    void refreshLeadIds();
  }, [refreshLeadIds]);

  async function handleAddToLeads(person: DirectoryPerson) {
    setAddingPersonId(person.id);
    try {
      await addPersonToLeads(person.id);
      setLeadIds((current) => new Set(current).add(person.id));
    } finally {
      setAddingPersonId(null);
    }
  }

  return (
    <PeopleDirectoryTable
      title="People"
      emptyMessage="No indexed people match this search."
      loadRows={fetchPeople}
      showAddToLeads
      leadPersonIds={leadIds}
      onAddToLeads={handleAddToLeads}
      addingPersonId={addingPersonId}
    />
  );
}
