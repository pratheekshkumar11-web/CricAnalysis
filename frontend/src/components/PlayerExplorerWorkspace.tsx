"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Activity, RefreshCw, Search } from "lucide-react";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusStates";
import { fetchPlayerDirectory, triggerComputePressure } from "@/services/analyticsService";
import type { PlayerDirectoryResponse } from "@/types/analytics";

const FORMAT_OPTIONS = ["", "T20", "HUNDRED", "ODI", "TEST", "T10", "FC", "LIST_A"];

export function PlayerExplorerWorkspace() {
  const [data, setData] = useState<PlayerDirectoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [computing, setComputing] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [formatCode, setFormatCode] = useState("");
  const [competitionId, setCompetitionId] = useState("");
  const [seasonId, setSeasonId] = useState("");

  const loadPlayers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchPlayerDirectory({
        q: query.trim() || undefined,
        formatCode: formatCode || undefined,
        competitionId: competitionId || undefined,
        seasonId: seasonId || undefined,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load player directory.");
    } finally {
      setLoading(false);
    }
  }, [query, formatCode, competitionId, seasonId]);

  useEffect(() => {
    void loadPlayers();
  }, [loadPlayers]);

  const handleComputePressure = async () => {
    setComputing(true);
    setError(null);
    setActionMsg(null);
    try {
      const res = await triggerComputePressure();
      setActionMsg(
        `Computed pre-delivery match states & BPS/WPS for ${res.deliveries_processed} deliveries across ${res.matches_processed} match(es) (v${res.calculation_version}).`
      );
      await loadPlayers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to compute match states.");
    } finally {
      setComputing(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 border-b border-[var(--border-subtle)] pb-4 sm:flex-row sm:items-center">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
            Phase 4 — Format-Aware Analytics Directory
          </span>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Player Explorer
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Search canonical players across formats, competitions, and seasons using validated delivery records.
          </p>
        </div>

        <button
          type="button"
          disabled={computing}
          onClick={() => void handleComputePressure()}
          className="inline-flex items-center gap-2 self-start rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-elevated)] disabled:opacity-50"
        >
          <Activity className={`h-3.5 w-3.5 text-[var(--accent-cyan)] ${computing ? "animate-spin" : ""}`} />
          <span>{computing ? "Computing Match States..." : "Recompute BPS / WPS States"}</span>
        </button>
      </div>

      {actionMsg && (
        <div className="rounded-md border border-lime-500/35 bg-lime-500/10 px-4 py-2.5 text-xs text-[var(--text-primary)]">
          {actionMsg}
        </div>
      )}

      {/* Search & Multi-Facet Filter Bar */}
      <section className="grid gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[var(--text-muted)]" />
          <input
            type="text"
            placeholder="Search player name..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] py-2 pl-9 pr-3 text-xs text-[var(--text-primary)]"
          />
        </div>

        <select
          aria-label="Filter by format"
          value={formatCode}
          onChange={(e) => setFormatCode(e.target.value)}
          className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
        >
          {FORMAT_OPTIONS.map((fmt) => (
            <option key={fmt || "ALL"} value={fmt}>
              {fmt ? `Format: ${fmt}` : "All Formats"}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by competition"
          value={competitionId}
          onChange={(e) => setCompetitionId(e.target.value)}
          className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
        >
          <option value="">All Competitions</option>
          {data?.filters.competitions.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} ({c.format_code})
            </option>
          ))}
        </select>

        <div className="flex gap-2">
          <select
            aria-label="Filter by season"
            value={seasonId}
            onChange={(e) => setSeasonId(e.target.value)}
            className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
          >
            <option value="">All Seasons</option>
            {data?.filters.seasons.map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => void loadPlayers()}
            className="rounded-md border border-[var(--border-subtle)] px-2.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            aria-label="Refresh players"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </section>

      {loading && !data && <LoadingState label="Querying validated player statistics..." />}
      {error && <ErrorState message={error} onRetry={() => void loadPlayers()} />}

      {data && data.items.length === 0 && (
        <EmptyState
          badge="No Matching Records"
          title="No Players Found for Current Filters"
          description="Import validated player and ball-by-ball datasets in Data Management, or clear your active format/competition filters."
        />
      )}

      {data && data.items.length > 0 && (
        <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <div className="mb-3 flex items-center justify-between text-xs text-[var(--text-muted)]">
            <span>
              Showing <strong className="font-mono text-[var(--text-primary)]">{data.items.length}</strong> of{" "}
              <strong className="font-mono text-[var(--text-primary)]">{data.total}</strong> player(s)
            </span>
            <span className="font-mono tabular-nums">
              Derived delivery states: {data.derived_states_count.toLocaleString()}
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs tabular-nums">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                  <th className="py-2.5 pr-4 font-medium">Player</th>
                  <th className="py-2.5 pr-3 font-medium">Country</th>
                  <th className="py-2.5 pr-3 font-medium">Identity</th>
                  <th className="py-2.5 pr-3 font-medium text-right">Runs</th>
                  <th className="py-2.5 pr-3 font-medium text-right">BF</th>
                  <th className="py-2.5 pr-3 font-medium text-right">Avg</th>
                  <th className="py-2.5 pr-3 font-medium text-right">SR</th>
                  <th className="py-2.5 pr-3 font-medium text-right">Wkts</th>
                  <th className="py-2.5 pr-3 font-medium text-right">Econ</th>
                  <th className="py-2.5 font-medium">Intelligence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {data.items.map((p) => (
                  <tr key={p.player_id} className="hover:bg-[var(--bg-surface-elevated)]">
                    <td className="py-2.5 pr-4 font-medium text-[var(--text-primary)]">
                      {p.canonical_name}
                    </td>
                    <td className="py-2.5 pr-3 text-[var(--text-secondary)]">
                      {p.country || "—"}
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-[11px] text-[var(--text-muted)]">
                      {p.identity_status}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono">{p.batting_runs}</td>
                    <td className="py-2.5 pr-3 text-right font-mono">{p.batting_balls}</td>
                    <td className="py-2.5 pr-3 text-right font-mono">
                      {p.batting_average !== null ? p.batting_average.toFixed(2) : "—"}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono">
                      {p.batting_strike_rate.toFixed(2)}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono">{p.bowling_wickets}</td>
                    <td className="py-2.5 pr-3 text-right font-mono">
                      {p.bowling_balls > 0 ? p.bowling_economy.toFixed(2) : "—"}
                    </td>
                    <td className="py-2.5">
                      <Link
                        href={`/intelligence?playerId=${p.player_id}`}
                        className="font-medium text-[var(--accent-cyan)] hover:underline"
                      >
                        Analyse →
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
