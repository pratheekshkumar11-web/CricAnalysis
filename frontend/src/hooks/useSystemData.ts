"use client";

import { useCallback, useEffect, useState } from "react";

import { fetchSystemHealth, fetchSystemOverview } from "@/services/systemService";
import type { HealthResponse, SystemOverviewResponse } from "@/types/system";

interface SystemDataState {
  health: HealthResponse | null;
  overview: SystemOverviewResponse | null;
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
}

export function useSystemData(): SystemDataState {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<SystemOverviewResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [healthRes, overviewRes] = await Promise.all([
        fetchSystemHealth(),
        fetchSystemOverview(),
      ]);
      setHealth(healthRes);
      setOverview(overviewRes);
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "Unable to communicate with the CricAnalysis backend API.";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return { health, overview, loading, error, refresh: load };
}
