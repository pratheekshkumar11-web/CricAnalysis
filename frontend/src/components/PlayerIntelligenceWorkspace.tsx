"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Activity, ShieldAlert } from "lucide-react";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusStates";
import { ProfileAnalyticalView } from "@/components/player-profile/ProfileAnalyticalView";
import { ProfileEvidenceView } from "@/components/player-profile/ProfileEvidenceView";
import { ProfileQuickView } from "@/components/player-profile/ProfileQuickView";
import {
  fetchPlayerDirectory,
  fetchPlayerIntelligence,
  triggerComputePressure,
} from "@/services/analyticsService";
import type { PlayerIntelligenceDetail, PlayerSummaryItem } from "@/types/analytics";

type ProfileTab = "quick" | "analytical" | "evidence";

export function PlayerIntelligenceWorkspace() {
  const searchParams = useSearchParams();
  const initialPlayerId = searchParams.get("playerId") || "";

  const [players, setPlayers] = useState<PlayerSummaryItem[]>([]);
  const [selectedId, setSelectedId] = useState(initialPlayerId);
  const [formatCode, setFormatCode] = useState("");
  const [activeTab, setActiveTab] = useState<ProfileTab>("quick");
  const [detail, setDetail] = useState<PlayerIntelligenceDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [computing, setComputing] = useState(false);

  const loadPlayersAndDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const dir = await fetchPlayerDirectory({ limit: 300 });
      setPlayers(dir.items);
      const targetId = selectedId || dir.items[0]?.player_id || "";
      if (targetId) {
        if (!selectedId) setSelectedId(targetId);
        const info = await fetchPlayerIntelligence(targetId, formatCode || undefined);
        setDetail(info);
      } else {
        setDetail(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load player intelligence.");
    } finally {
      setLoading(false);
    }
  }, [selectedId, formatCode]);

  useEffect(() => {
    void loadPlayersAndDetail();
  }, [loadPlayersAndDetail]);

  const handleRecompute = async () => {
    setComputing(true);
    try {
      await triggerComputePressure();
      await loadPlayersAndDetail();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to compute BPS/WPS states.");
    } finally {
      setComputing(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Persistent Header & Player/Format Selectors */}
      <div className="flex flex-col justify-between gap-3 border-b border-[var(--border-subtle)] pb-4 sm:flex-row sm:items-center">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
            Phase 6 — 3-Level Player Intelligence &amp; Analytics Dashboard
          </span>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Player Intelligence
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Quick overview, interactive batting/bowling &amp; pressure dashboards, consistency heatmap, and full evidence provenance.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select player"
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs text-[var(--text-primary)]"
          >
            {players.map((p) => (
              <option key={p.player_id} value={p.player_id}>
                {p.canonical_name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter format"
            value={formatCode}
            onChange={(e) => setFormatCode(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs text-[var(--text-primary)]"
          >
            <option value="">All Formats</option>
            <option value="T20">T20</option>
            <option value="HUNDRED">The Hundred</option>
            <option value="ODI">ODI</option>
            <option value="TEST">Test</option>
            <option value="T10">T10</option>
            <option value="FC">First-Class</option>
            <option value="LIST_A">List A</option>
          </select>
        </div>
      </div>

      {loading && !detail && <LoadingState label="Computing player intelligence..." />}
      {error && <ErrorState message={error} onRetry={() => void loadPlayersAndDetail()} />}

      {!loading && !error && !detail && (
        <EmptyState
          badge="No Validated Deliveries"
          title="No Player Data Available Yet"
          description="Ingest validated ball-by-ball cricket datasets in Data Management to view phase-wise batting, bowling, and pressure analytics."
        />
      )}

      {detail && (
        <>
          {!detail.pressure_states_computed && (
            <div className="flex flex-col justify-between gap-3 rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-xs sm:flex-row sm:items-center">
              <div className="flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 shrink-0 text-amber-400" />
                <span>
                  Pre-delivery match states &amp; BPS/WPS pressure scores have not been computed for these deliveries yet.
                </span>
              </div>
              <button
                type="button"
                disabled={computing}
                onClick={() => void handleRecompute()}
                className="inline-flex items-center gap-1.5 rounded bg-amber-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-amber-400 disabled:opacity-50"
              >
                <Activity className="h-3.5 w-3.5" />
                <span>{computing ? "Computing..." : "Compute BPS / WPS Now"}</span>
              </button>
            </div>
          )}

          {/* 3-Level Tab Switcher */}
          <div
            role="tablist"
            aria-label="Player Profile Views"
            className="flex flex-wrap gap-2 border-b border-[var(--border-subtle)] pb-2"
          >
            {(
              [
                ["quick", "Quick View"],
                ["analytical", "Analytical & Pressure"],
                ["evidence", "Evidence & Provenance"],
              ] as const
            ).map(([tabKey, label]) => (
              <button
                key={tabKey}
                type="button"
                role="tab"
                aria-selected={activeTab === tabKey}
                onClick={() => setActiveTab(tabKey)}
                className={`rounded-md px-3.5 py-2 text-xs font-medium transition-colors ${
                  activeTab === tabKey
                    ? "bg-cyan-500/20 text-[var(--accent-cyan)] ring-1 ring-cyan-400/50"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface)] hover:text-[var(--text-primary)]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {activeTab === "quick" && <ProfileQuickView detail={detail} />}
          {activeTab === "analytical" && <ProfileAnalyticalView detail={detail} />}
          {activeTab === "evidence" && (
            <ProfileEvidenceView detail={detail} formatCode={formatCode || "ALL"} />
          )}
        </>
      )}
    </div>
  );
}
