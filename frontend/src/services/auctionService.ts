import { apiFetch, apiUpload } from "@/lib/api";
import type {
  AuctionCandidateItem,
  AuctionDashboardData,
  FranchiseConfigItem,
  GlobalPoolItem,
  OrganizationItem,
  SeasonRuleItem,
  ShortlistStrategyItem,
} from "@/types/auction";

export async function fetchOrganizations(): Promise<OrganizationItem[]> {
  return apiFetch<OrganizationItem[]>("/api/v1/auction/organizations");
}

export async function createOrganization(name: string): Promise<OrganizationItem> {
  return apiFetch<OrganizationItem>("/api/v1/auction/organizations", {
    method: "POST",
    body: JSON.stringify({ name, organization_type: "FRANCHISE" }),
  });
}

export async function fetchSeasonRules(): Promise<SeasonRuleItem[]> {
  return apiFetch<SeasonRuleItem[]>("/api/v1/auction/rules");
}

export async function upsertSeasonRule(
  payload: Omit<SeasonRuleItem, "id" | "is_active">
): Promise<SeasonRuleItem> {
  return apiFetch<SeasonRuleItem>("/api/v1/auction/rules", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function uploadOfficialAuctionList(formData: FormData): Promise<Record<string, unknown>> {
  return apiUpload<Record<string, unknown>>("/api/v1/auction/pool/upload", formData);
}

export async function fetchOfficialPool(
  competitionName: string,
  seasonLabel: string
): Promise<AuctionCandidateItem[]> {
  const qs = new URLSearchParams({ competition_name: competitionName, season_label: seasonLabel });
  return apiFetch<AuctionCandidateItem[]>(`/api/v1/auction/pool?${qs.toString()}`);
}

export async function fetchGlobalPool(
  competitionName: string,
  seasonLabel: string
): Promise<GlobalPoolItem[]> {
  const qs = new URLSearchParams({ competition_name: competitionName, season_label: seasonLabel });
  return apiFetch<GlobalPoolItem[]>(`/api/v1/auction/pool/global?${qs.toString()}`);
}

export async function resolveCandidate(
  candidateId: string,
  action: "LINK_PLAYER" | "CREATE_PLAYER" | "MARK_UNAVAILABLE" | "MARK_AVAILABLE",
  playerId?: string
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(`/api/v1/auction/pool/${candidateId}/resolve`, {
    method: "POST",
    body: JSON.stringify({ action, player_id: playerId ?? null, actor_label: "franchise_analyst" }),
  });
}

export async function fetchFranchiseConfig(
  orgId: string,
  competitionName: string,
  seasonLabel: string
): Promise<FranchiseConfigItem | null> {
  const qs = new URLSearchParams({
    organization_id: orgId,
    competition_name: competitionName,
    season_label: seasonLabel,
  });
  return apiFetch<FranchiseConfigItem | null>(`/api/v1/auction/requirements?${qs.toString()}`);
}

export async function saveFranchiseConfig(
  orgId: string,
  payload: FranchiseConfigItem
): Promise<FranchiseConfigItem> {
  return apiFetch<FranchiseConfigItem>(`/api/v1/auction/requirements?organization_id=${encodeURIComponent(orgId)}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function fetchShortlist(
  orgId: string,
  competitionName: string,
  seasonLabel: string
): Promise<ShortlistStrategyItem[]> {
  const qs = new URLSearchParams({
    organization_id: orgId,
    competition_name: competitionName,
    season_label: seasonLabel,
  });
  return apiFetch<ShortlistStrategyItem[]>(`/api/v1/auction/shortlist?${qs.toString()}`);
}

export async function addToShortlist(
  orgId: string,
  payload: {
    player_id: string;
    competition_name: string;
    season_label: string;
    target_role?: string;
    priority_tier?: string;
  }
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(`/api/v1/auction/shortlist?organization_id=${encodeURIComponent(orgId)}`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function approveShortlistItem(
  orgId: string,
  itemId: string,
  status: "APPROVED" | "DEFERRED" | "PASSED",
  approvedByName: string,
  humanMaxBidOverride?: number
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(
    `/api/v1/auction/shortlist/${itemId}/approve?organization_id=${encodeURIComponent(orgId)}`,
    {
      method: "POST",
      body: JSON.stringify({
        status,
        approved_by_name: approvedByName,
        human_max_bid_override: humanMaxBidOverride ?? null,
      }),
    }
  );
}

export async function removeShortlistItem(orgId: string, itemId: string): Promise<void> {
  await apiFetch<Record<string, unknown>>(
    `/api/v1/auction/shortlist/${itemId}?organization_id=${encodeURIComponent(orgId)}`,
    { method: "DELETE" }
  );
}

export async function fetchAuctionDashboard(
  orgId: string,
  competitionName: string,
  seasonLabel: string
): Promise<AuctionDashboardData> {
  const qs = new URLSearchParams({
    organization_id: orgId,
    competition_name: competitionName,
    season_label: seasonLabel,
  });
  return apiFetch<AuctionDashboardData>(`/api/v1/auction/dashboard?${qs.toString()}`);
}
