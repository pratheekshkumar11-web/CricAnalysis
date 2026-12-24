import { apiFetch } from "@/lib/api";
import type {
  ComputePressureResult,
  PlayerDirectoryResponse,
  PlayerIntelligenceDetail,
} from "@/types/analytics";

export interface PlayerDirectoryQuery {
  q?: string;
  formatCode?: string;
  competitionId?: string;
  seasonId?: string;
  teamId?: string;
  country?: string;
  primaryRole?: string;
  battingStyle?: string;
  bowlingStyle?: string;
  auctionStatus?: string;
  minCoveragePct?: number;
  minBalls?: number;
  sortBy?: string;
  sortDir?: "asc" | "desc";
  limit?: number;
}

export async function fetchPlayerDirectory(
  params: PlayerDirectoryQuery
): Promise<PlayerDirectoryResponse> {
  const qs = new URLSearchParams();
  if (params.q) qs.set("q", params.q);
  if (params.formatCode) qs.set("format_code", params.formatCode);
  if (params.competitionId) qs.set("competition_id", params.competitionId);
  if (params.seasonId) qs.set("season_id", params.seasonId);
  if (params.teamId) qs.set("team_id", params.teamId);
  if (params.country) qs.set("country", params.country);
  if (params.primaryRole) qs.set("primary_role", params.primaryRole);
  if (params.battingStyle) qs.set("batting_style", params.battingStyle);
  if (params.bowlingStyle) qs.set("bowling_style", params.bowlingStyle);
  if (params.auctionStatus && params.auctionStatus !== "ALL") {
    qs.set("auction_status", params.auctionStatus);
  }
  if (params.minCoveragePct && params.minCoveragePct > 0) {
    qs.set("min_coverage_pct", String(params.minCoveragePct));
  }
  if (params.minBalls && params.minBalls > 0) {
    qs.set("min_balls", String(params.minBalls));
  }
  if (params.sortBy) qs.set("sort_by", params.sortBy);
  if (params.sortDir) qs.set("sort_dir", params.sortDir);
  if (params.limit) qs.set("limit", String(params.limit));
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
