"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Activity, ArrowDown, ArrowUp, Filter, RefreshCw, Search, X } from "lucide-react";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusStates";
import { fetchPlayerDirectory, triggerComputePressure } from "@/services/analyticsService";
import type { PlayerDirectoryResponse } from "@/types/analytics";

const FORMAT_OPTIONS = ["", "T20", "HUNDRED", "ODI", "TEST", "T10", "FC", "LIST_A"];

type SortKey =
  | "canonical_name"
  | "matches"
  | "batting_runs"
  | "batting_balls"
  | "batting_average"
  | "batting_strike_rate"
  | "bowling_wickets"
  | "bowling_economy"
  | "data_coverage_pct";

export function PlayerExplorerWorkspace() {
  const [data, setData] = useState<PlayerDirectoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [computing, setComputing] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [showAdvanced, setShowAdvanced] = useState(false);

  // All 11 requested Phase 6 filters
  const [query, setQuery] = useState("");
  const [formatCode, setFormatCode] = useState("");
  const [competitionId, setCompetitionId] = useState("");
  const [seasonId, setSeasonId] = useState("");
  const [teamId, setTeamId] = useState("");
  const [country, setCountry] = useState("");
  const [primaryRole, setPrimaryRole] = useState("");
  const [battingStyle, setBattingStyle] = useState("");
  const [bowlingStyle, setBowlingStyle] = useState("");
  const [auctionStatus, setAuctionStatus] = useState("ALL");
  const [minCoveragePct, setMinCoveragePct] = useState(0);
  const [minBalls, setMinBalls] = useState(0);

  // Server-backed sorting
  const [sortBy, setSortBy] = useState<SortKey>("canonical_name");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const loadPlayers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchPlayerDirectory({
        q: query.trim() || undefined,
        formatCode: formatCode || undefined,
        competitionId: competitionId || undefined,
        seasonId: seasonId || undefined,
        teamId: teamId || undefined,
        country: country || undefined,
        primaryRole: primaryRole || undefined,
        battingStyle: battingStyle || undefined,
        bowlingStyle: bowlingStyle || undefined,
        auctionStatus,
        minCoveragePct,
        minBalls,
        sortBy,
        sortDir,
        limit: 200,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load player directory.");
    } finally {
      setLoading(false);
    }
  }, [
    query,
    formatCode,
    competitionId,
    seasonId,
    teamId,
    country,
    primaryRole,
    battingStyle,
    bowlingStyle,
    auctionStatus,
    minCoveragePct,
    minBalls,
    sortBy,
    sortDir,
  ]);

  useEffect(() => {
    void loadPlayers();
  }, [loadPlayers]);

  const handleSort = (col: SortKey) => {
    if (sortBy === col) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(col);
      setSortDir(col === "canonical_name" || col === "bowling_economy" ? "asc" : "desc");
    }
  };

  const clearFilters = () => {
    setQuery("");
    setFormatCode("");
    setCompetitionId("");
    setSeasonId("");
    setTeamId("");
    setCountry("");
    setPrimaryRole("");
    setBattingStyle("");
    setBowlingStyle("");
    setAuctionStatus("ALL");
    setMinCoveragePct(0);
    setMinBalls(0);
    setSortBy("canonical_name");
    setSortDir("asc");
  };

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

  const SortIcon = ({ col }: { col: SortKey }) => {
    if (sortBy !== col) return null;
    return sortDir === "asc" ? (
      <ArrowUp className="ml-1 inline h-3 w-3 text-[var(--accent-cyan)]" />
    ) : (
      <ArrowDown className="ml-1 inline h-3 w-3 text-[var(--accent-cyan)]" />
    );
  };

  const activeFilterCount = [
    query,
    formatCode,
    competitionId,
    seasonId,
    teamId,
    country,
    primaryRole,
    battingStyle,
    bowlingStyle,
    auctionStatus !== "ALL" ? auctionStatus : "",
    minCoveragePct > 0 ? String(minCoveragePct) : "",
    minBalls > 0 ? String(minBalls) : "",
  ].filter(Boolean).length;

  return (
    <div className="space-y-5">
      <div className="flex flex-col justify-between gap-3 border-b border-[var(--border-subtle)] pb-4 sm:flex-row sm:items-center">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
            Phase 6 — Multi-Facet Player Explorer
          </span>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Player Explorer
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Search, filter, and sort canonical players across formats, teams, auction pools, and validated data coverage.
          </p>
        </div>

        <button
          type="button"
          disabled={computing}
          onClick={() => void handleComputePressure()}
          className="inline-flex items-center gap-2 self-start rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-elevated)] disabled:opacity-50"
        >
          <Activity
            className={`h-3.5 w-3.5 text-[var(--accent-cyan)] ${computing ? "animate-spin" : ""}`}
          />
          <span>{computing ? "Computing Match States..." : "Recompute BPS / WPS States"}</span>
        </button>
      </div>

      {actionMsg && (
        <div className="rounded-md border border-lime-500/35 bg-lime-500/10 px-4 py-2.5 text-xs text-[var(--text-primary)]">
          {actionMsg}
        </div>
      )}

      {/* Search & Multi-Facet Filter Bar */}
      <section className="space-y-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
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
            aria-label="Filter by auction availability"
            value={auctionStatus}
            onChange={(e) => setAuctionStatus(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
          >
            <option value="ALL">All Pools (Global + Auction)</option>
            <option value="OFFICIAL_POOL">Official Auction Pool Only</option>
            <option value="GLOBAL_ONLY">Global Scouting Only</option>
          </select>

          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setShowAdvanced((v) => !v)}
              className="flex flex-1 items-center justify-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-2.5 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-slate-800"
            >
              <Filter className="h-3.5 w-3.5 text-[var(--accent-cyan)]" />
              <span>Filters{activeFilterCount > 0 ? ` (${activeFilterCount})` : ""}</span>
            </button>
            <button
              type="button"
              onClick={() => void loadPlayers()}
              className="rounded-md border border-[var(--border-subtle)] px-2.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              aria-label="Refresh players"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>

        {/* Advanced 11-facet filters */}
        <div
          className={`grid gap-3 border-t border-[var(--border-subtle)] pt-3 sm:grid-cols-2 lg:grid-cols-4 ${
            showAdvanced ? "" : "hidden lg:grid"
          }`}
        >
          <select
            aria-label="Filter by country"
            value={country}
            onChange={(e) => setCountry(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
          >
            <option value="">All Countries</option>
            {(data?.filters.countries ?? []).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by team"
            value={teamId}
            onChange={(e) => setTeamId(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
          >
            <option value="">All Teams</option>
            {(data?.filters.teams ?? []).map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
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
            {(data?.filters.competitions ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.format_code})
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by season"
            value={seasonId}
            onChange={(e) => setSeasonId(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
          >
            <option value="">All Seasons</option>
            {(data?.filters.seasons ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by role"
            value={primaryRole}
            onChange={(e) => setPrimaryRole(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
          >
            <option value="">All Roles</option>
            {(data?.filters.roles ?? []).map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by batting style"
            value={battingStyle}
            onChange={(e) => setBattingStyle(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
          >
            <option value="">All Batting Styles</option>
            {(data?.filters.batting_styles ?? []).map((bs) => (
              <option key={bs} value={bs}>
                {bs}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by bowling style"
            value={bowlingStyle}
            onChange={(e) => setBowlingStyle(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs text-[var(--text-primary)]"
          >
            <option value="">All Bowling Styles</option>
            {(data?.filters.bowling_styles ?? []).map((bw) => (
              <option key={bw} value={bw}>
                {bw}
              </option>
            ))}
          </select>

          <div className="flex gap-2">
            <select
              aria-label="Filter by minimum data coverage"
              value={minCoveragePct}
              onChange={(e) => setMinCoveragePct(Number(e.target.value))}
              className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-2.5 py-2 text-xs text-[var(--text-primary)]"
            >
              <option value={0}>Coverage: Any</option>
              <option value={50}>Coverage ≥ 50%</option>
              <option value={80}>Coverage ≥ 80%</option>
              <option value={100}>Coverage = 100%</option>
            </select>
            {activeFilterCount > 0 && (
              <button
                type="button"
                onClick={clearFilters}
                aria-label="Clear filters"
                className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] px-2.5 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                <X className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Clear</span>
              </button>
            )}
          </div>
        </div>
      </section>

      {loading && !data && <LoadingState label="Querying validated player statistics..." />}
      {error && <ErrorState message={error} onRetry={() => void loadPlayers()} />}

      {data && data.items.length === 0 && (
        <EmptyState
          badge="No Matching Records"
          title="No Players Found for Current Filters"
          description="Import validated player and ball-by-ball datasets in Data Management, or clear your active filters."
        />
      )}

      {data && data.items.length > 0 && (
        <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 sm:p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--text-muted)]">
            <span>
              Showing{" "}
              <strong className="font-mono text-[var(--text-primary)]">{data.items.length}</strong>{" "}
              of{" "}
              <strong className="font-mono text-[var(--text-primary)]">{data.total}</strong>{" "}
              player(s)
            </span>
            <span className="font-mono tabular-nums">
              Derived delivery states: {data.derived_states_count.toLocaleString()}
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[920px] border-collapse text-left text-xs tabular-nums">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                  <th className="py-2.5 pr-4 font-medium">
                    <button type="button" onClick={() => handleSort("canonical_name")} className="hover:text-[var(--text-primary)]">
                      Player <SortIcon col="canonical_name" />
                    </button>
                  </th>
                  <th className="py-2.5 pr-3 font-medium">Role / Pool</th>
                  <th className="py-2.5 pr-3 font-medium text-right">
                    <button type="button" onClick={() => handleSort("matches")} className="hover:text-[var(--text-primary)]">
                      M <SortIcon col="matches" />
                    </button>
                  </th>
                  <th className="py-2.5 pr-3 font-medium text-right">
                    <button type="button" onClick={() => handleSort("batting_runs")} className="hover:text-[var(--text-primary)]">
                      Runs <SortIcon col="batting_runs" />
                    </button>
                  </th>
                  <th className="py-2.5 pr-3 font-medium text-right">
                    <button type="button" onClick={() => handleSort("batting_balls")} className="hover:text-[var(--text-primary)]">
                      BF <SortIcon col="batting_balls" />
                    </button>
                  </th>
                  <th className="py-2.5 pr-3 font-medium text-right">
                    <button type="button" onClick={() => handleSort("batting_average")} className="hover:text-[var(--text-primary)]">
                      Avg <SortIcon col="batting_average" />
                    </button>
                  </th>
                  <th className="py-2.5 pr-3 font-medium text-right">
                    <button type="button" onClick={() => handleSort("batting_strike_rate")} className="hover:text-[var(--text-primary)]">
                      SR <SortIcon col="batting_strike_rate" />
                    </button>
                  </th>
                  <th className="py-2.5 pr-3 font-medium text-right">
                    <button type="button" onClick={() => handleSort("bowling_wickets")} className="hover:text-[var(--text-primary)]">
                      Wkts <SortIcon col="bowling_wickets" />
                    </button>
                  </th>
                  <th className="py-2.5 pr-3 font-medium text-right">
                    <button type="button" onClick={() => handleSort("bowling_economy")} className="hover:text-[var(--text-primary)]">
                      Econ <SortIcon col="bowling_economy" />
                    </button>
                  </th>
                  <th className="py-2.5 pr-3 font-medium text-right">
                    <button type="button" onClick={() => handleSort("data_coverage_pct")} className="hover:text-[var(--text-primary)]">
                      Coverage <SortIcon col="data_coverage_pct" />
                    </button>
                  </th>
                  <th className="py-2.5 font-medium">Profile</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {data.items.map((p) => (
                  <tr key={p.player_id} className="hover:bg-[var(--bg-surface-elevated)]">
                    <td className="py-2.5 pr-4">
                      <div className="font-medium text-[var(--text-primary)]">
                        {p.canonical_name}
                      </div>
                      <div className="text-[11px] text-[var(--text-muted)]">
                        {p.country || "—"}
                        {p.teams && p.teams.length > 0 ? ` · ${p.teams.slice(0, 2).join(", ")}` : ""}
                      </div>
                    </td>
                    <td className="py-2.5 pr-3">
                      <div className="text-[var(--text-secondary)]">{p.primary_role || "—"}</div>
                      <span
                        className={`mt-0.5 inline-block rounded px-1.5 py-0.5 font-mono text-[10px] ${
                          p.auction_status === "OFFICIAL_POOL"
                            ? "bg-lime-500/15 text-lime-400"
                            : "bg-slate-800 text-slate-400"
                        }`}
                      >
                        {p.auction_status === "OFFICIAL_POOL" ? "OFFICIAL AUCTION" : "GLOBAL"}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono">{p.matches ?? 0}</td>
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
                    <td className="py-2.5 pr-3 text-right font-mono">
                      <span
                        className={
                          (p.data_coverage_pct ?? 0) >= 80
                            ? "text-lime-400"
                            : (p.data_coverage_pct ?? 0) > 0
                            ? "text-amber-300"
                            : "text-[var(--text-muted)]"
                        }
                      >
                        {(p.data_coverage_pct ?? 0).toFixed(0)}%
                      </span>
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
