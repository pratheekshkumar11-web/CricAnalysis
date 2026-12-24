"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, GitCompare } from "lucide-react";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusStates";
import { fetchPlayerDirectory } from "@/services/analyticsService";
import { comparePlayers, computeReliability } from "@/services/mlService";
import type { PlayerSummaryItem } from "@/types/analytics";
import type { PlayerComparisonResponse } from "@/types/ml";

export function PlayerComparisonWorkspace() {
  const [directory, setDirectory] = useState<PlayerSummaryItem[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [formatCode, setFormatCode] = useState("ALL");
  const [comparison, setComparison] = useState<PlayerComparisonResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDirectory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const dir = await fetchPlayerDirectory({});
      setDirectory(dir.items);
      if (dir.items.length >= 2) {
        const defaults = dir.items.slice(0, Math.min(3, dir.items.length)).map((p) => p.player_id);
        setSelectedIds(defaults);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load players for comparison.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDirectory();
  }, [loadDirectory]);

  const runComparison = useCallback(async () => {
    if (selectedIds.length < 2) {
      setComparison(null);
      return;
    }
    setError(null);
    try {
      const res = await comparePlayers(selectedIds, formatCode);
      setComparison(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison request failed.");
    }
  }, [selectedIds, formatCode]);

  useEffect(() => {
    if (selectedIds.length >= 2) {
      void runComparison();
    }
  }, [selectedIds, formatCode, runComparison]);

  const togglePlayer = (pid: string) => {
    setSelectedIds((prev) => {
      if (prev.includes(pid)) return prev.filter((id) => id !== pid);
      if (prev.length >= 3) return [...prev.slice(1), pid];
      return [...prev, pid];
    });
  };

  const chartData = useMemo(() => {
    if (!comparison) return [];
    return comparison.players.map((p) => ({
      name: p.canonical_name,
      Quality: p.batting_reliability?.performance_quality_score ?? p.bowling_reliability?.performance_quality_score ?? 0,
      Reliability: p.batting_reliability?.reliability_score ?? p.bowling_reliability?.reliability_score ?? 0,
      Confidence: p.batting_reliability?.evidence_confidence_score ?? p.bowling_reliability?.evidence_confidence_score ?? 0,
    }));
  }, [comparison]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 border-b border-[var(--border-subtle)] pb-4 sm:flex-row sm:items-center">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
            Phase 5 — Side-by-Side Evaluation &amp; Reliability Comparison
          </span>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Player Comparison
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Compare 2 to 3 canonical players across batting/bowling metrics, high-pressure splits, Empirical Bayes quality, reliability, and evidence confidence.
          </p>
        </div>
        <button
          type="button"
          onClick={async () => {
            try {
              await computeReliability(formatCode);
              await runComparison();
            } catch (err) {
              setError(err instanceof Error ? err.message : "Failed to compute reliability.");
            }
          }}
          className="inline-flex items-center gap-2 self-start rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-elevated)]"
        >
          <GitCompare className="h-3.5 w-3.5 text-[var(--accent-cyan)]" />
          <span>Refresh Reliability Profiles</span>
        </button>
      </div>

      {loading && <LoadingState label="Loading canonical players..." />}
      {error && <ErrorState message={error} onRetry={() => void loadDirectory()} />}

      {!loading && directory.length < 2 && (
        <EmptyState
          title="Need at Least 2 Players"
          description="Ingest validated ball-by-ball datasets in Data Management to compare players side-by-side."
        />
      )}

      {!loading && directory.length >= 2 && (
        <>
          <section className="space-y-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-semibold text-[var(--text-primary)]">
                Select 2–3 Players ({selectedIds.length} selected)
              </div>
              <select
                aria-label="Format filter"
                value={formatCode}
                onChange={(e) => setFormatCode(e.target.value)}
                className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-2.5 py-1 text-xs text-[var(--text-primary)]"
              >
                {["ALL", "T20", "HUNDRED", "ODI", "TEST", "T10", "FC", "LIST_A"].map((f) => (
                  <option key={f} value={f}>
                    {f}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-wrap gap-2">
              {directory.slice(0, 24).map((p) => {
                const active = selectedIds.includes(p.player_id);
                return (
                  <button
                    key={p.player_id}
                    type="button"
                    onClick={() => togglePlayer(p.player_id)}
                    className={`rounded-md border px-2.5 py-1 text-xs transition-colors ${
                      active
                        ? "border-cyan-400 bg-cyan-500/20 font-medium text-[var(--text-primary)]"
                        : "border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {p.canonical_name}
                  </button>
                );
              })}
            </div>
          </section>

          {comparison && comparison.sample_size_warnings.length > 0 && (
            <div className="rounded-md border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-[var(--text-primary)]">
              <div className="flex items-center gap-1.5 font-semibold text-amber-300">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>Sample-Size Disparity Warning</span>
              </div>
              <ul className="mt-1 list-disc space-y-0.5 pl-5">
                {comparison.sample_size_warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          {comparison && (
            <>
              <section className="overflow-x-auto rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                <table className="w-full min-w-[640px] text-left text-xs">
                  <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                    <tr>
                      <th className="py-2 pr-4 font-medium">Metric</th>
                      {comparison.players.map((p) => (
                        <th key={p.player_id} className="py-2 pr-4 font-semibold text-[var(--text-primary)]">
                          {p.canonical_name}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)] font-mono">
                    <tr>
                      <td className="py-2 pr-4 font-sans text-[var(--text-secondary)]">Identity Status</td>
                      {comparison.players.map((p) => (
                        <td key={p.player_id} className="py-2 pr-4">{p.identity_status}</td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2 pr-4 font-sans text-[var(--text-secondary)]">Batting Runs / Balls</td>
                      {comparison.players.map((p) => (
                        <td key={p.player_id} className="py-2 pr-4">
                          {p.batting_overall.runs ?? 0} / {p.batting_overall.balls_faced ?? 0}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2 pr-4 font-sans text-[var(--text-secondary)]">Batting SR / Avg</td>
                      {comparison.players.map((p) => (
                        <td key={p.player_id} className="py-2 pr-4">
                          {p.batting_overall.strike_rate ?? "—"} / {p.batting_overall.batting_average ?? "—"}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2 pr-4 font-sans text-[var(--text-secondary)]">High-Pressure Bat SR</td>
                      {comparison.players.map((p) => (
                        <td key={p.player_id} className="py-2 pr-4">
                          {p.batting_high_pressure?.strike_rate ?? "—"}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2 pr-4 font-sans text-[var(--text-secondary)]">Bowling Wickets / Econ</td>
                      {comparison.players.map((p) => (
                        <td key={p.player_id} className="py-2 pr-4">
                          {p.bowling_overall.wickets ?? 0} / {p.bowling_overall.economy_rate ?? "—"}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2 pr-4 font-sans text-[var(--text-secondary)]">Performance Quality (EB)</td>
                      {comparison.players.map((p) => (
                        <td key={p.player_id} className="py-2 pr-4 text-cyan-300">
                          {p.batting_reliability?.performance_quality_score ??
                            p.bowling_reliability?.performance_quality_score ??
                            "Not computed"}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2 pr-4 font-sans text-[var(--text-secondary)]">Reliability (Consistency)</td>
                      {comparison.players.map((p) => (
                        <td key={p.player_id} className="py-2 pr-4">
                          {p.batting_reliability?.reliability_score ??
                            p.bowling_reliability?.reliability_score ??
                            "Not computed"}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2 pr-4 font-sans text-[var(--text-secondary)]">Evidence Confidence</td>
                      {comparison.players.map((p) => (
                        <td key={p.player_id} className="py-2 pr-4">
                          {p.batting_reliability?.evidence_confidence_score ??
                            p.bowling_reliability?.evidence_confidence_score ??
                            "Not computed"}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2 pr-4 font-sans text-[var(--text-secondary)]">95% CI / Shrinkage k</td>
                      {comparison.players.map((p) => {
                        const rel = p.batting_reliability ?? p.bowling_reliability;
                        return (
                          <td key={p.player_id} className="py-2 pr-4">
                            {rel
                              ? `[${rel.ci_lower}, ${rel.ci_upper}] (k=${rel.shrinkage_k})`
                              : "—"}
                          </td>
                        );
                      })}
                    </tr>
                  </tbody>
                </table>
              </section>

              <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
                <h2 className="mb-3 text-sm font-semibold text-[var(--text-primary)]">
                  3-Pillar Reliability Profile Comparison (0–100)
                </h2>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                      <XAxis dataKey="name" tick={{ fill: "#94a3b8", fontSize: 12 }} />
                      <YAxis domain={[0, 100]} tick={{ fill: "#94a3b8", fontSize: 12 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="Quality" fill="#22d3ee" />
                      <Bar dataKey="Reliability" fill="#a3e635" />
                      <Bar dataKey="Confidence" fill="#fbbf24" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>
            </>
          )}
        </>
      )}
    </div>
  );
}
