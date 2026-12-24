"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, ShieldAlert } from "lucide-react";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusStates";
import { PlayerReliabilityPanel } from "@/components/PlayerReliabilityPanel";
import {
  fetchPlayerDirectory,
  fetchPlayerIntelligence,
  triggerComputePressure,
} from "@/services/analyticsService";
import type {
  PlayerIntelligenceDetail,
  PlayerSummaryItem,
} from "@/types/analytics";

const PRESSURE_TIERS = ["LOW", "MODERATE", "HIGH", "CRITICAL", "HIGH_OR_CRITICAL"];

export function PlayerIntelligenceWorkspace() {
  const searchParams = useSearchParams();
  const initialPlayerId = searchParams.get("playerId") || "";

  const [players, setPlayers] = useState<PlayerSummaryItem[]>([]);
  const [selectedId, setSelectedId] = useState(initialPlayerId);
  const [formatCode, setFormatCode] = useState("");
  const [detail, setDetail] = useState<PlayerIntelligenceDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [computing, setComputing] = useState(false);

  const loadPlayersAndDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const dir = await fetchPlayerDirectory({});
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

  const pressureChartData = useMemo(() => {
    if (!detail) return [];
    return ["LOW", "MODERATE", "HIGH", "CRITICAL"].map((tier) => {
      const bat = detail.batting.by_pressure_tier[tier];
      const bowl = detail.bowling.by_pressure_tier[tier];
      return {
        tier,
        battingSR: bat?.balls_faced ? bat.strike_rate : 0,
        battingBalls: bat?.balls_faced ?? 0,
        bowlingEcon: bowl?.legal_balls ? bowl.economy_rate : 0,
        bowlingBalls: bowl?.legal_balls ?? 0,
      };
    });
  }, [detail]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 border-b border-[var(--border-subtle)] pb-4 sm:flex-row sm:items-center">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
            Phase 4 — Cricket Statistics &amp; BPS/WPS Pressure Analysis
          </span>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Player Intelligence
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Format-aware batting, bowling, phase splits, pace/spin matchups, and pressure response.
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

          {/* Player Header Summary */}
          <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-xl font-semibold text-[var(--text-primary)]">
                  {detail.player.canonical_name}
                </h2>
                <p className="mt-1 text-xs text-[var(--text-secondary)]">
                  {detail.player.country || "Country unspecified"} ·{" "}
                  {detail.player.primary_role || "Role unspecified"} ·{" "}
                  {detail.player.batting_style || "Batting style —"} ·{" "}
                  {detail.player.bowling_style || "Bowling style —"}
                </p>
              </div>
              <span className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-2.5 py-1 font-mono text-xs text-[var(--accent-cyan)]">
                Identity: {detail.player.identity_status}
              </span>
            </div>

            {/* Overall Batting & Bowling KPI Strip */}
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
                <div className="text-[11px] uppercase text-[var(--text-muted)]">Batting Summary</div>
                <div className="mt-1 font-mono text-lg font-semibold tabular-nums">
                  {detail.batting.overall.runs} runs ({detail.batting.overall.balls_faced} balls)
                </div>
                <div className="mt-0.5 font-mono text-xs text-[var(--text-secondary)]">
                  Avg: {detail.batting.overall.batting_average ?? "—"} · SR:{" "}
                  {detail.batting.overall.strike_rate} · Dot: {detail.batting.overall.dot_ball_percentage}%
                </div>
              </div>

              <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
                <div className="text-[11px] uppercase text-[var(--text-muted)]">
                  Batting Expected Delta
                </div>
                <div className="mt-1 font-mono text-lg font-semibold tabular-nums">
                  {detail.batting.overall.runs_above_expected >= 0 ? "+" : ""}
                  {detail.batting.overall.runs_above_expected} runs vs exp
                </div>
                <div className="mt-0.5 font-mono text-xs text-[var(--text-secondary)]">
                  4s: {detail.batting.overall.fours} · 6s: {detail.batting.overall.sixes} · Boundary:{" "}
                  {detail.batting.overall.boundary_percentage}%
                </div>
              </div>

              <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
                <div className="text-[11px] uppercase text-[var(--text-muted)]">Bowling Summary</div>
                <div className="mt-1 font-mono text-lg font-semibold tabular-nums">
                  {detail.bowling.overall.wickets} wkts · {detail.bowling.overall.overs} overs
                </div>
                <div className="mt-0.5 font-mono text-xs text-[var(--text-secondary)]">
                  Econ: {detail.bowling.overall.economy_rate} · Avg:{" "}
                  {detail.bowling.overall.bowling_average ?? "—"} · Maidens: {detail.bowling.overall.maidens}
                </div>
              </div>

              <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
                <div className="text-[11px] uppercase text-[var(--text-muted)]">
                  Bowling Expected Delta
                </div>
                <div className="mt-1 font-mono text-lg font-semibold tabular-nums">
                  {detail.bowling.overall.runs_saved_vs_expected >= 0 ? "+" : ""}
                  {detail.bowling.overall.runs_saved_vs_expected} runs saved
                </div>
                <div className="mt-0.5 font-mono text-xs text-[var(--text-secondary)]">
                  Wkts vs Exp: {detail.bowling.overall.wickets_above_expected >= 0 ? "+" : ""}
                  {detail.bowling.overall.wickets_above_expected} · Dot:{" "}
                  {detail.bowling.overall.dot_ball_percentage}%
                </div>
              </div>
            </div>
          </section>

          {/* Pressure Tier Performance Table & Chart */}
          <section className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Batting Under BPS Pressure Tiers
              </h3>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs tabular-nums">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                      <th className="py-2 pr-3 font-medium">BPS Tier</th>
                      <th className="py-2 pr-3 text-right font-medium">Balls</th>
                      <th className="py-2 pr-3 text-right font-medium">Runs</th>
                      <th className="py-2 pr-3 text-right font-medium">SR</th>
                      <th className="py-2 pr-3 text-right font-medium">Dot %</th>
                      <th className="py-2 text-right font-medium">Vs Exp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {PRESSURE_TIERS.map((tier) => {
                      const row = detail.batting.by_pressure_tier[tier];
                      return (
                        <tr key={tier}>
                          <td className="py-2 pr-3 font-mono font-medium">{tier}</td>
                          <td className="py-2 pr-3 text-right font-mono">{row?.balls_faced ?? 0}</td>
                          <td className="py-2 pr-3 text-right font-mono">{row?.runs ?? 0}</td>
                          <td className="py-2 pr-3 text-right font-mono">
                            {row?.balls_faced ? row.strike_rate.toFixed(1) : "—"}
                          </td>
                          <td className="py-2 pr-3 text-right font-mono">
                            {row?.balls_faced ? `${row.dot_ball_percentage.toFixed(1)}%` : "—"}
                          </td>
                          <td className="py-2 text-right font-mono">
                            {row?.balls_faced ? row.runs_above_expected.toFixed(2) : "—"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Strike Rate &amp; Economy by Situation Pressure
              </h3>
              <div className="mt-3 h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={pressureChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#22304a" />
                    <XAxis dataKey="tier" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0f172a",
                        borderColor: "#22304a",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="battingSR" name="Batting SR" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="bowlingEcon" name="Bowling Econ" fill="#a3e635" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </section>

          {/* Phase Splits & Pace/Spin Breakdown */}
          <section className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Phase-Wise Batting &amp; Bowling
              </h3>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs tabular-nums">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                      <th className="py-2 pr-3 font-medium">Phase</th>
                      <th className="py-2 pr-3 text-right font-medium">Bat Runs (BF)</th>
                      <th className="py-2 pr-3 text-right font-medium">Bat SR</th>
                      <th className="py-2 pr-3 text-right font-medium">Bowl Overs</th>
                      <th className="py-2 text-right font-medium">Bowl Econ (W)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {["POWERPLAY", "MIDDLE", "DEATH", "EARLY", "OLD_BALL"].map((phase) => {
                      const bat = detail.batting.by_phase[phase];
                      const bowl = detail.bowling.by_phase[phase];
                      if (!bat && !bowl) return null;
                      return (
                        <tr key={phase}>
                          <td className="py-2 pr-3 font-mono font-medium">{phase}</td>
                          <td className="py-2 pr-3 text-right font-mono">
                            {bat ? `${bat.runs} (${bat.balls_faced})` : "—"}
                          </td>
                          <td className="py-2 pr-3 text-right font-mono">
                            {bat?.balls_faced ? bat.strike_rate.toFixed(1) : "—"}
                          </td>
                          <td className="py-2 pr-3 text-right font-mono">
                            {bowl ? bowl.overs : "—"}
                          </td>
                          <td className="py-2 text-right font-mono">
                            {bowl?.legal_balls ? `${bowl.economy_rate.toFixed(2)} (${bowl.wickets})` : "—"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Format &amp; Competition Breakdown
              </h3>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs tabular-nums">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                      <th className="py-2 pr-3 font-medium">Competition</th>
                      <th className="py-2 pr-3 text-right font-medium">Runs (BF)</th>
                      <th className="py-2 pr-3 text-right font-medium">SR</th>
                      <th className="py-2 pr-3 text-right font-medium">Wkts</th>
                      <th className="py-2 text-right font-medium">Econ</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {Array.from(
                      new Set([
                        ...Object.keys(detail.batting.by_competition),
                        ...Object.keys(detail.bowling.by_competition),
                      ])
                    ).map((comp) => {
                      const bat = detail.batting.by_competition[comp];
                      const bowl = detail.bowling.by_competition[comp];
                      return (
                        <tr key={comp}>
                          <td className="py-2 pr-3 font-medium">{comp}</td>
                          <td className="py-2 pr-3 text-right font-mono">
                            {bat ? `${bat.runs} (${bat.balls_faced})` : "—"}
                          </td>
                          <td className="py-2 pr-3 text-right font-mono">
                            {bat?.balls_faced ? bat.strike_rate.toFixed(1) : "—"}
                          </td>
                          <td className="py-2 pr-3 text-right font-mono">
                            {bowl ? bowl.wickets : "—"}
                          </td>
                          <td className="py-2 text-right font-mono">
                            {bowl?.legal_balls ? bowl.economy_rate.toFixed(2) : "—"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </section>

          <PlayerReliabilityPanel
            playerId={detail.player.id}
            formatCode={formatCode || "ALL"}
          />
        </>
      )}
    </div>
  );
}
