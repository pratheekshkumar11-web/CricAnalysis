import { apiFetch } from "@/lib/api";
import type {
  HealthResponse,
  ModuleReadiness,
  SystemOverviewResponse,
} from "@/types/system";

export async function fetchSystemHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/api/v1/system/health");
}

export async function fetchSystemOverview(): Promise<SystemOverviewResponse> {
  return apiFetch<SystemOverviewResponse>("/api/v1/system/overview");
}

export async function fetchSystemModules(): Promise<ModuleReadiness[]> {
  return apiFetch<ModuleReadiness[]>("/api/v1/system/modules");
}
