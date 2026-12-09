import { getSessionUser } from '@/lib/auth';

const API = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

export type AuthUser = {
  id: number;
  email: string;
  phone: string;
  full_name: string | null;
  role: string;
};

export type AuthResponse = {
  user: AuthUser;
  message: string;
};

export type DirectoryPerson = {
  id: number;
  full_name: string;
  headline: string | null;
  location: string | null;
  email: string | null;
  phone: string | null;
  current_company: string | null;
  source_count: number;
  lead_id?: number;
};

export type DirectoryResult = {
  total: number;
  items: DirectoryPerson[];
};

function detailMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== 'object') return fallback;
  const detail = (payload as { detail?: unknown }).detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0];
    if (first && typeof first === 'object' && 'msg' in first) {
      return String((first as { msg: unknown }).msg);
    }
  }
  return fallback;
}

function authHeaders(extra?: HeadersInit): HeadersInit {
  const user = getSessionUser();
  return {
    ...(extra ?? {}),
    ...(user ? { 'X-User-Id': String(user.id) } : {}),
  };
}

export async function registerAccount(input: {
  email: string;
  phone: string;
  password: string;
  full_name?: string;
}): Promise<AuthResponse> {
  const res = await fetch(`${API}/api/v1/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Registration failed (${res.status})`));
  }
  return payload as AuthResponse;
}

export async function loginAccount(input: {
  email: string;
  password: string;
}): Promise<AuthResponse> {
  const res = await fetch(`${API}/api/v1/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Sign in failed (${res.status})`));
  }
  return payload as AuthResponse;
}

export async function fetchPeople(params: {
  q?: string;
  limit: number;
  offset: number;
}): Promise<DirectoryResult> {
  const search = new URLSearchParams({
    q: params.q ?? '',
    company: '',
    limit: String(params.limit),
    offset: String(params.offset),
  });
  const res = await fetch(`${API}/api/v1/people?${search.toString()}`);
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to load people (${res.status})`));
  }
  return payload as DirectoryResult;
}

export async function fetchLeads(params: {
  q?: string;
  limit: number;
  offset: number;
}): Promise<DirectoryResult> {
  const search = new URLSearchParams({
    q: params.q ?? '',
    limit: String(params.limit),
    offset: String(params.offset),
  });
  const res = await fetch(`${API}/api/v1/leads?${search.toString()}`, {
    headers: authHeaders(),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to load leads (${res.status})`));
  }
  return payload as DirectoryResult;
}

export async function fetchLeadPersonIds(): Promise<number[]> {
  const res = await fetch(`${API}/api/v1/leads/person-ids`, {
    headers: authHeaders(),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to load lead ids (${res.status})`));
  }
  return (payload as { person_ids: number[] }).person_ids;
}

export async function addPersonToLeads(personId: number): Promise<{ lead_id: number; person_id: number; message: string }> {
  const res = await fetch(`${API}/api/v1/leads`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ person_id: personId }),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to add lead (${res.status})`));
  }
  return payload as { lead_id: number; person_id: number; message: string };
}

export type ManualLeadInput = {
  full_name: string;
  headline?: string;
  company?: string;
  location?: string;
  email?: string;
  phone?: string;
};

export async function createManualLead(input: ManualLeadInput): Promise<{ lead_id: number; person_id: number; message: string }> {
  const res = await fetch(`${API}/api/v1/leads/manual`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(input),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to create lead (${res.status})`));
  }
  return payload as { lead_id: number; person_id: number; message: string };
}

export async function updateLead(
  leadId: number,
  input: ManualLeadInput,
): Promise<{ lead_id: number; person_id: number; message: string; person?: DirectoryPerson }> {
  const res = await fetch(`${API}/api/v1/leads/${leadId}`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(input),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to update lead (${res.status})`));
  }
  return payload as { lead_id: number; person_id: number; message: string; person?: DirectoryPerson };
}

export async function deleteLead(leadId: number): Promise<void> {
  const res = await fetch(`${API}/api/v1/leads/${leadId}`, {
    method: 'DELETE',
    headers: authHeaders(),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => null);
    throw new Error(detailMessage(payload, `Failed to delete lead (${res.status})`));
  }
}

export type Campaign = {
  id: number;
  name: string;
  description: string | null;
  objective: string | null;
  target_audience: string | null;
  system_prompt: string | null;
  tone_style: string | null;
  personalization_instructions: string | null;
  email_length: string | null;
  call_to_action: string | null;
  email_sending_mode: string | null;
  status: string;
  member_count: number;
  created_at: string;
};

export type CampaignInput = {
  name: string;
  description?: string;
  objective?: string;
  target_audience?: string;
  system_prompt?: string;
  tone_style?: string;
  personalization_instructions?: string;
  email_length?: string;
  call_to_action?: string;
  email_sending_mode?: string;
  status?: string;
};

export type CampaignListResult = {
  total: number;
  items: Campaign[];
};

export type CampaignMember = DirectoryPerson & {
  member_id: number;
  email_subject?: string | null;
  email_body?: string | null;
  email_status?: string;
  email_generated_at?: string | null;
  email_sent_at?: string | null;
  email_send_error?: string | null;
  latest_execution_id?: string | null;
};

export type EmailAccount = {
  id: number;
  provider: string;
  email_address: string;
  display_name?: string | null;
  is_default: boolean;
  created_at: string;
  updated_at?: string | null;
};

export type SendMemberResult = {
  member_id: number;
  person_id: number;
  full_name: string;
  status: string;
  error?: string | null;
  email_status?: string | null;
};

export type SendCampaignResult = {
  campaign_id: number;
  sent_count: number;
  failed_count: number;
  skipped_count: number;
  results: SendMemberResult[];
  message: string;
};

export type GeneratedCampaignEmail = {
  member_id: number;
  person_id: number;
  full_name: string;
  email_subject: string;
  email_body: string;
  email_status: string;
  email_generated_at: string | null;
  email_send_error?: string | null;
  execution_id?: string | null;
};

export type CampaignExecution = {
  id: string;
  campaign_id: number;
  member_id: number;
  person_id: number;
  status: string;
  config_version: number;
  email_subject: string | null;
  email_body: string | null;
  personalization_rationale: string | null;
  research_summary: string | null;
  research_sources: unknown[] | null;
  error_code: string | null;
  error_message: string | null;
  retryable: boolean;
  dispatch_attempts: number;
  n8n_execution_ref: string | null;
  created_at: string;
  dispatched_at: string | null;
  completed_at: string | null;
};

export type RunCampaignResult = {
  campaign_id: number;
  status: string;
  queued_count: number;
  skipped_count: number;
  generated_count: number;
  failed_count: number;
  execution_ids: string[];
  results: GeneratedCampaignEmail[];
  message: string;
};

export type CampaignDetail = {
  campaign: Campaign;
  members: CampaignMember[];
};

export async function fetchCampaigns(params?: { q?: string }): Promise<CampaignListResult> {
  const search = new URLSearchParams({ q: params?.q ?? '' });
  const res = await fetch(`${API}/api/v1/campaigns?${search.toString()}`, {
    headers: authHeaders(),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to load campaigns (${res.status})`));
  }
  return payload as CampaignListResult;
}

export async function createCampaign(input: CampaignInput): Promise<Campaign> {
  const res = await fetch(`${API}/api/v1/campaigns`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(input),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to create campaign (${res.status})`));
  }
  return payload as Campaign;
}

export async function fetchCampaignDetail(campaignId: number, q = ''): Promise<CampaignDetail> {
  const search = new URLSearchParams({ q });
  const res = await fetch(`${API}/api/v1/campaigns/${campaignId}?${search.toString()}`, {
    headers: authHeaders(),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to load campaign (${res.status})`));
  }
  return payload as CampaignDetail;
}

export async function fetchCampaignExecution(
  campaignId: number,
  executionId: string,
): Promise<CampaignExecution> {
  const res = await fetch(`${API}/api/v1/campaigns/${campaignId}/executions/${executionId}`, {
    headers: authHeaders(),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to load execution (${res.status})`));
  }
  return payload as CampaignExecution;
}

export async function updateCampaign(
  campaignId: number,
  input: Partial<CampaignInput>,
): Promise<Campaign> {
  const res = await fetch(`${API}/api/v1/campaigns/${campaignId}`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(input),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to update campaign (${res.status})`));
  }
  return payload as Campaign;
}

export async function deleteCampaign(campaignId: number): Promise<void> {
  const res = await fetch(`${API}/api/v1/campaigns/${campaignId}`, {
    method: 'DELETE',
    headers: authHeaders(),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => null);
    throw new Error(detailMessage(payload, `Failed to delete campaign (${res.status})`));
  }
}

export async function addLeadToCampaign(
  campaignId: number,
  personId: number,
): Promise<{ member_id: number; campaign_id: number; person_id: number; message: string }> {
  const res = await fetch(`${API}/api/v1/campaigns/${campaignId}/members`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ person_id: personId }),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to add to campaign (${res.status})`));
  }
  return payload as { member_id: number; campaign_id: number; person_id: number; message: string };
}

export async function removeCampaignMember(campaignId: number, memberId: number): Promise<void> {
  const res = await fetch(`${API}/api/v1/campaigns/${campaignId}/members/${memberId}`, {
    method: 'DELETE',
    headers: authHeaders(),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => null);
    throw new Error(detailMessage(payload, `Failed to remove member (${res.status})`));
  }
}

export async function runCampaign(campaignId: number): Promise<RunCampaignResult> {
  const res = await fetch(`${API}/api/v1/campaigns/${campaignId}/run`, {
    method: 'POST',
    headers: authHeaders(),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to run campaign (${res.status})`));
  }
  return payload as RunCampaignResult;
}

export async function generateCampaignMemberEmail(
  campaignId: number,
  memberId: number,
  force = false,
): Promise<CampaignExecution> {
  const search = new URLSearchParams({ force: String(force) });
  const res = await fetch(
    `${API}/api/v1/campaigns/${campaignId}/members/${memberId}/generate-email?${search.toString()}`,
    {
      method: 'POST',
      headers: authHeaders(),
    },
  );
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to generate email (${res.status})`));
  }
  return payload as CampaignExecution;
}

export async function updateCampaignMemberEmail(
  campaignId: number,
  memberId: number,
  input: { email_subject: string; email_body: string },
): Promise<CampaignMember> {
  const res = await fetch(`${API}/api/v1/campaigns/${campaignId}/members/${memberId}/email`, {
    method: 'PATCH',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(input),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to save draft (${res.status})`));
  }
  return payload as CampaignMember;
}

export async function sendCampaignMemberEmail(
  campaignId: number,
  memberId: number,
  options?: { account_id?: number; force?: boolean },
): Promise<SendMemberResult> {
  const search = new URLSearchParams({ force: String(options?.force ?? false) });
  const res = await fetch(
    `${API}/api/v1/campaigns/${campaignId}/members/${memberId}/send?${search.toString()}`,
    {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ account_id: options?.account_id ?? null }),
    },
  );
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to send email (${res.status})`));
  }
  return payload as SendMemberResult;
}

export async function sendCampaignEmails(
  campaignId: number,
  options?: { member_ids?: number[]; account_id?: number; force?: boolean },
): Promise<SendCampaignResult> {
  const res = await fetch(`${API}/api/v1/campaigns/${campaignId}/send`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({
      member_ids: options?.member_ids ?? null,
      account_id: options?.account_id ?? null,
      force: options?.force ?? false,
    }),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to send campaign emails (${res.status})`));
  }
  return payload as SendCampaignResult;
}

export async function fetchEmailAccounts(): Promise<{ total: number; items: EmailAccount[] }> {
  const res = await fetch(`${API}/api/v1/email-accounts`, { headers: authHeaders() });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to load email accounts (${res.status})`));
  }
  return payload as { total: number; items: EmailAccount[] };
}

export async function startEmailAccountOAuth(provider: 'google' | 'microsoft'): Promise<string> {
  const res = await fetch(`${API}/api/v1/email-accounts/oauth/${provider}/start`, {
    headers: authHeaders(),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to start ${provider} connect (${res.status})`));
  }
  return (payload as { authorize_url: string }).authorize_url;
}

export async function setDefaultEmailAccount(accountId: number): Promise<EmailAccount> {
  const res = await fetch(`${API}/api/v1/email-accounts/${accountId}/default`, {
    method: 'POST',
    headers: authHeaders(),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Failed to set default account (${res.status})`));
  }
  return payload as EmailAccount;
}

export async function disconnectEmailAccount(accountId: number): Promise<void> {
  const res = await fetch(`${API}/api/v1/email-accounts/${accountId}`, {
    method: 'DELETE',
    headers: authHeaders(),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => null);
    throw new Error(detailMessage(payload, `Failed to disconnect account (${res.status})`));
  }
}

export type CrustdataSearchFilters = {
  name?: string;
  company?: string;
  title?: string;
  country?: string;
  city?: string;
  limit?: number;
};

export type CrustdataRole = {
  company: string | null;
  title: string | null;
};

export type CrustdataEducation = {
  school: string | null;
  degree: string | null;
};

export type CrustdataPerson = {
  crustdata_person_id: number | null;
  full_name: string;
  headline: string | null;
  current_title: string | null;
  current_company: string | null;
  summary: string | null;
  location: string | null;
  city: string | null;
  state: string | null;
  country: string | null;
  languages: string[];
  current_roles: CrustdataRole[];
  past_roles: CrustdataRole[];
  education: CrustdataEducation[];
  profile_url: string | null;
  email: string | null;
  email_status: string | null;
  phone: string | null;
  source: 'crustdata';
};

export type CrustdataSearchResult = {
  total: number;
  items: CrustdataPerson[];
};

export type EnrichContactResult = {
  crustdata_person_id: number | null;
  email: string | null;
  email_status: string | null;
  phone: string | null;
};

export async function searchCrustdataPeople(
  filters: CrustdataSearchFilters,
): Promise<CrustdataSearchResult> {
  const res = await fetch(`${API}/api/v1/crustdata/search`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      name: filters.name ?? '',
      company: filters.company ?? '',
      title: filters.title ?? '',
      country: filters.country ?? '',
      city: filters.city ?? '',
      limit: filters.limit ?? 25,
    }),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Crustdata search failed (${res.status})`));
  }
  return payload as CrustdataSearchResult;
}

export async function enrichCrustdataContact(input: {
  crustdata_person_id?: number | null;
  profile_url?: string | null;
}): Promise<EnrichContactResult> {
  const res = await fetch(`${API}/api/v1/chat/enrich-contact`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      crustdata_person_id: input.crustdata_person_id ?? undefined,
      profile_url: input.profile_url ?? undefined,
    }),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(detailMessage(payload, `Contact enrich failed (${res.status})`));
  }
  return payload as EnrichContactResult;
}
