import { apiFetch } from "@/lib/api";
import type {
  ComputePressureResult,
  PlayerDirectoryResponse,
  PlayerIntelligenceDetail,
} from "@/types/analytics";

export async function fetchPlayerDirectory(params: {
  q?: string;
  formatCode?: string;
  competitionId?: string;
  seasonId?: string;
}): Promise<PlayerDirectoryResponse> {
  const qs = new URLSearchParams();
  if (params.q) qs.set("q", params.q);
  if (params.formatCode) qs.set("format_code", params.formatCode);
  if (params.competitionId) qs.set("competition_id", params.competitionId);
  if (params.seasonId) qs.set("season_id", params.seasonId);
  const query = qs.toString();
  return apiFetch<PlayerDirectoryResponse>(`/api/v1/analytics/players${query ? `?${query}` : ""}`);
}

export async function fetchPlayerIntelligence(
  playerId: string,
  formatCode?: string
): Promise<PlayerIntelligenceDetail> {
  const qs = new URLSearchParams();
  if (formatCode) qs.set("format_code", formatCode);
  const query = qs.toString();
  return apiFetch<PlayerIntelligenceDetail>(
    `/api/v1/analytics/players/${playerId}${query ? `?${query}` : ""}`
  );
}

export async function triggerComputePressure(matchId?: string): Promise<ComputePressureResult> {
  return apiFetch<ComputePressureResult>("/api/v1/analytics/compute-pressure", {
    method: "POST",
    body: JSON.stringify({ match_id: matchId ?? null }),
  });
}
