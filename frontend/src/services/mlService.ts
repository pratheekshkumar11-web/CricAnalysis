import { apiFetch } from "@/lib/api";
import type {
  ArchetypesResponse,
  ComputeReliabilityResponse,
  DataAuditResult,
  ModelRegistryItem,
  PlayerComparisonResponse,
  PlayerReliabilitySummary,
  TrainingRunItem,
} from "@/types/ml";

export async function fetchMLDataAudit(formatCode?: string): Promise<DataAuditResult> {
  const qs = formatCode ? `?format_code=${encodeURIComponent(formatCode)}` : "";
  return apiFetch<DataAuditResult>(`/api/v1/ml/audit${qs}`);
}

export async function triggerMLTraining(formatCode?: string): Promise<TrainingRunItem> {
  return apiFetch<TrainingRunItem>("/api/v1/ml/train", {
    method: "POST",
    body: JSON.stringify({ format_code: formatCode || null, version_tag: "5.0.0" }),
  });
}

export async function fetchTrainingRuns(): Promise<TrainingRunItem[]> {
  return apiFetch<TrainingRunItem[]>("/api/v1/ml/runs");
}

export async function fetchModelRegistry(): Promise<ModelRegistryItem[]> {
  return apiFetch<ModelRegistryItem[]>("/api/v1/ml/models");
}

export async function reviewModel(
  modelId: string,
  action: "APPROVE" | "REJECT",
  reason?: string
): Promise<ModelRegistryItem> {
  return apiFetch<ModelRegistryItem>(`/api/v1/ml/models/${modelId}/review`, {
    method: "POST",
    body: JSON.stringify({ action, reason: reason || null }),
  });
}

export async function computeReliability(formatCode = "ALL"): Promise<ComputeReliabilityResponse> {
  return apiFetch<ComputeReliabilityResponse>("/api/v1/ml/reliability/compute", {
    method: "POST",
    body: JSON.stringify({ format_code: formatCode }),
  });
}

export async function fetchPlayerReliability(
  playerId: string,
  formatCode = "ALL"
): Promise<PlayerReliabilitySummary> {
  return apiFetch<PlayerReliabilitySummary>(
    `/api/v1/ml/reliability/${playerId}?format_code=${encodeURIComponent(formatCode)}`
  );
}

export async function fetchArchetypes(): Promise<ArchetypesResponse> {
  return apiFetch<ArchetypesResponse>("/api/v1/ml/archetypes");
}

export async function comparePlayers(
  playerIds: string[],
  formatCode = "ALL"
): Promise<PlayerComparisonResponse> {
  const qs = new URLSearchParams({
    player_ids: playerIds.join(","),
    format_code: formatCode,
  });
  return apiFetch<PlayerComparisonResponse>(`/api/v1/ml/compare?${qs.toString()}`);
}
