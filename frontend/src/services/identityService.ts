import { apiFetch } from "@/lib/api";

export interface IdentityCandidateMatch {
  player_id: string;
  canonical_name: string;
  country: string | null;
  date_of_birth: string | null;
  identity_status: string;
}

export interface IdentityQueueItem {
  id: string;
  data_source_id: string;
  ingestion_job_id: string | null;
  raw_name: string;
  normalized_name: string;
  external_key: string | null;
  provisional_player_id: string | null;
  candidate_matches: IdentityCandidateMatch[];
  resolution_reason: string;
  status: string;
  resolved_player_id: string | null;
  created_at: string;
}

export async function fetchIdentityQueue(status = "PENDING"): Promise<IdentityQueueItem[]> {
  return apiFetch<IdentityQueueItem[]>(`/api/v1/identity/queue?status=${status}`);
}

export async function resolveIdentityQueueItem(
  queueId: string,
  action: "LINK_EXISTING" | "CREATE_NEW",
  targetPlayerId?: string
): Promise<IdentityQueueItem> {
  return apiFetch<IdentityQueueItem>(`/api/v1/identity/queue/${queueId}/resolve`, {
    method: "POST",
    body: JSON.stringify({
      action,
      target_player_id: targetPlayerId ?? null,
    }),
  });
}
