"use client";

import React, { useMemo } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { PlayerIntelligenceDetail } from "@/types/analytics";

const PRESSURE_TIERS = ["LOW", "MODERATE", "HIGH", "CRITICAL", "HIGH_OR_CRITICAL"];

const TOOLTIP_STYLE = {
  backgroundColor: "#0f172a",
  borderColor: "#22304a",
  fontSize: "12px",
};

export function ProfileAnalyticalView({ detail }: { detail: PlayerIntelligenceDetail }) {
  const bPress = detail.pressure_dashboard?.batter;
  const wPress = detail.pressure_dashboard?.bowler;
  const matchRows = useMemo(() => detail.match_by_match ?? [], [detail.match_by_match]);

  const seasonData = useMemo(() => {
    const keys = Array.from(
      new Set([
        ...Object.keys(detail.batting.by_season),
        ...Object.keys(detail.bowling.by_season),
      ])
    ).sort();
    return keys.map((season) => ({
      season,
      battingSR: detail.batting.by_season[season]?.strike_rate ?? 0,
      battingRuns: detail.batting.by_season[season]?.runs ?? 0,
      bowlingEcon: detail.bowling.by_season[season]?.economy_rate ?? 0,
    }));
  }, [detail]);

  const phaseData = useMemo(() => {
    return ["POWERPLAY", "MIDDLE", "DEATH", "EARLY", "OLD_BALL"]
      .filter((p) => detail.batting.by_phase[p] || detail.bowling.by_phase[p])
      .map((phase) => ({
        phase,
        battingSR: detail.batting.by_phase[phase]?.strike_rate ?? 0,
        bowlingEcon: detail.bowling.by_phase[phase]?.economy_rate ?? 0,
      }));
  }, [detail]);

  const pressureTierData = useMemo(() => {
    return ["LOW", "MODERATE", "HIGH", "CRITICAL"].map((tier) => ({
      tier,
      battingSR: detail.batting.by_pressure_tier[tier]?.balls_faced
        ? detail.batting.by_pressure_tier[tier].strike_rate
        : 0,
      bowlingEcon: detail.bowling.by_pressure_tier[tier]?.legal_balls
        ? detail.bowling.by_pressure_tier[tier].economy_rate
        : 0,
    }));
  }, [detail]);

  const pressureDistData = useMemo(() => {
    const dist = detail.pressure_dashboard?.distribution;
    return ["LOW", "MODERATE", "HIGH", "CRITICAL"].map((tier) => ({
      tier,
      batterBalls: dist?.batter?.[tier] ?? 0,
      bowlerBalls: dist?.bowler?.[tier] ?? 0,
    }));
  }, [detail]);

  const formatData = useMemo(() => {
    const keys = Array.from(
      new Set([
        ...Object.keys(detail.batting.by_format),
        ...Object.keys(detail.bowling.by_format),
      ])
    ).sort();
    return keys.map((fmt) => ({
      format: fmt,
      battingSR: detail.batting.by_format[fmt]?.strike_rate ?? 0,
      bowlingEcon: detail.bowling.by_format[fmt]?.economy_rate ?? 0,
      runs: detail.batting.by_format[fmt]?.runs ?? 0,
      wickets: detail.bowling.by_format[fmt]?.wickets ?? 0,
    }));
  }, [detail]);

  const expectedVsActualData = useMemo(
    () => [
      {
        metric: "Batting Runs",
        Actual: detail.batting.overall.runs,
        Expected: detail.batting.overall.expected_runs,
      },
      {
        metric: "Bowling Runs",
        Actual: detail.bowling.overall.runs_conceded,
        Expected: detail.bowling.overall.expected_runs_conceded,
      },
    ],
    [detail]
  );

  const matchChartData = useMemo(
    () =>
      matchRows.map((m, i) => ({
        label: m.match_date ? m.match_date.slice(5) : `M${i + 1}`,
        runs: m.bat_runs,
        wickets: m.bowl_wickets,
        batDelta: m.bat_delta_vs_expected,
      })),
    [matchRows]
  );

  const paceSpinData = useMemo(
    () =>
      ["PACE", "SPIN", "UNKNOWN"]
        .filter((t) => detail.batting.vs_bowling_type[t])
        .map((type) => ({
          type,
          strikeRate: detail.batting.vs_bowling_type[type].strike_rate,
          dotPct: detail.batting.vs_bowling_type[type].dot_ball_percentage,
        })),
    [detail]
  );

  return (
    <div className="space-y-6">
      {/* Separate Batter & Bowler Pressure Dashboards */}
      <section className="grid gap-5 lg:grid-cols-2">
        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
            Batter Pressure Dashboard (High / Critical BPS)
          </h3>
          <div className="mt-3 grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-3">
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">Pressure SR</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {bPress?.pressure_strike_rate?.toFixed(1) ?? "—"}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">Pressure Avg</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {bPress?.pressure_average?.toFixed(1) ?? "—"}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">Dismissal / 100b</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {bPress?.pressure_dismissal_rate_per_100?.toFixed(2) ?? "—"}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">HP Innings (Balls)</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {bPress?.high_pressure_innings ?? 0} ({bPress?.high_pressure_balls ?? 0}b)
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">Chase SR (Balls)</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {bPress?.chase_performance?.balls_faced
                  ? `${bPress.chase_performance.strike_rate.toFixed(1)} (${bPress.chase_performance.balls_faced}b)`
                  : "—"}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">Collapse SR (Balls)</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {bPress?.collapse_response?.balls_faced
                  ? `${bPress.collapse_response.strike_rate.toFixed(1)} (${bPress.collapse_response.balls_faced}b)`
                  : "—"}
              </div>
            </div>
          </div>
          {bPress?.death_over_performance && (
            <div className="mt-3 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 font-mono text-[11px] text-[var(--text-secondary)]">
              Death overs: {bPress.death_over_performance.runs} runs ({bPress.death_over_performance.balls_faced}b) · SR{" "}
              {bPress.death_over_performance.strike_rate.toFixed(1)} · Boundary{" "}
              {bPress.death_over_performance.boundary_percentage.toFixed(1)}%
            </div>
          )}
        </div>

        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-lime-400">
            Bowler Pressure Dashboard (High / Critical WPS)
          </h3>
          <div className="mt-3 grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-3">
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">Pressure Econ</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {wPress?.pressure_economy?.toFixed(2) ?? "—"}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">Pressure Wkts</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {wPress?.pressure_wickets ?? 0}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">Pressure Dot %</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {wPress?.pressure_dot_pct !== null && wPress?.pressure_dot_pct !== undefined
                  ? `${wPress.pressure_dot_pct.toFixed(1)}%`
                  : "—"}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">Boundary Conc %</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {wPress?.pressure_boundary_conceded_pct !== null &&
                wPress?.pressure_boundary_conceded_pct !== undefined
                  ? `${wPress.pressure_boundary_conceded_pct.toFixed(1)}%`
                  : "—"}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">Small-Total Defence</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {wPress?.small_total_defence?.legal_balls
                  ? `${wPress.small_total_defence.economy_rate.toFixed(2)} (${wPress.small_total_defence.wickets}w)`
                  : "—"}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-2.5">
              <div className="text-[10px] uppercase text-[var(--text-muted)]">Runs Saved vs Exp</div>
              <div className="mt-0.5 font-mono text-base font-semibold">
                {wPress
                  ? `${wPress.pressure_runs_saved_vs_expected >= 0 ? "+" : ""}${wPress.pressure_runs_saved_vs_expected}`
                  : "—"}
              </div>
            </div>
          </div>
          {wPress?.death_over_performance && (
            <div className="mt-3 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 font-mono text-[11px] text-[var(--text-secondary)]">
              Death overs: {wPress.death_over_performance.overs} ov · Econ{" "}
              {wPress.death_over_performance.economy_rate.toFixed(2)} · Wkts{" "}
              {wPress.death_over_performance.wickets}
            </div>
          )}
        </div>
      </section>

      {/* Pressure Tier Table + Bar Chart */}
      <section className="grid gap-5 lg:grid-cols-2">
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
              <BarChart data={pressureTierData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#22304a" />
                <XAxis dataKey="tier" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend />
                <Bar dataKey="battingSR" name="Batting SR" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                <Bar dataKey="bowlingEcon" name="Bowling Econ" fill="#a3e635" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      {/* Season Performance Line Chart + Pressure Distribution */}
      <section className="grid gap-5 lg:grid-cols-2">
        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Season Performance Trend
          </h3>
          <div className="mt-3 h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={seasonData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#22304a" />
                <XAxis dataKey="season" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend />
                <Line type="monotone" dataKey="battingSR" name="Batting SR" stroke="#38bdf8" strokeWidth={2} />
                <Line type="monotone" dataKey="bowlingEcon" name="Bowling Econ" stroke="#a3e635" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Pressure Delivery Distribution
          </h3>
          <div className="mt-3 h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={pressureDistData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#22304a" />
                <XAxis dataKey="tier" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend />
                <Bar dataKey="batterBalls" name="BPS Balls Faced" fill="#22d3ee" radius={[3, 3, 0, 0]} />
                <Bar dataKey="bowlerBalls" name="WPS Balls Bowled" fill="#fbbf24" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      {/* Phase-Wise Bar Chart + Expected vs Actual Chart */}
      <section className="grid gap-5 lg:grid-cols-2">
        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Phase-Wise Performance Chart
          </h3>
          <div className="mt-3 h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={phaseData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#22304a" />
                <XAxis dataKey="phase" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend />
                <Bar dataKey="battingSR" name="Bat SR" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                <Bar dataKey="bowlingEcon" name="Bowl Econ" fill="#a3e635" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Expected vs Actual Performance
          </h3>
          <div className="mt-3 h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={expectedVsActualData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#22304a" />
                <XAxis dataKey="metric" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend />
                <Bar dataKey="Actual" fill="#22d3ee" radius={[3, 3, 0, 0]} />
                <Bar dataKey="Expected" fill="#64748b" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      {/* Match-by-Match Chart + Format & Pace/Spin Splits */}
      <section className="grid gap-5 lg:grid-cols-2">
        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Match-by-Match Performance
          </h3>
          <div className="mt-3 h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={matchChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#22304a" />
                <XAxis dataKey="label" tick={{ fontSize: 10, fill: "#94a3b8" }} />
                <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend />
                <Bar dataKey="runs" name="Runs" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                <Bar dataKey="wickets" name="Wickets" fill="#a3e635" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Format Comparison &amp; vs Pace / Spin
          </h3>
          <div className="mt-3 grid gap-4 sm:grid-cols-2">
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={formatData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#22304a" />
                  <XAxis dataKey="format" tick={{ fontSize: 10, fill: "#94a3b8" }} />
                  <YAxis tick={{ fontSize: 10, fill: "#94a3b8" }} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                  <Bar dataKey="battingSR" name="Bat SR" fill="#22d3ee" />
                  <Bar dataKey="bowlingEcon" name="Bowl Econ" fill="#a3e635" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={paceSpinData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#22304a" />
                  <XAxis dataKey="type" tick={{ fontSize: 10, fill: "#94a3b8" }} />
                  <YAxis tick={{ fontSize: 10, fill: "#94a3b8" }} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                  <Bar dataKey="strikeRate" name="Bat SR vs Type" fill="#fbbf24" />
                  <Bar dataKey="dotPct" name="Dot %" fill="#64748b" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </section>

      {/* Consistency Heatmap (No radar chart used anywhere) */}
      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Match-by-Match Consistency Heatmap (Delta vs Expected)
          </h3>
          <span className="font-mono text-[10px] text-[var(--text-muted)]">
            Green = above expectation · Neutral = near par · Rose = below expectation
          </span>
        </div>
        {matchRows.length === 0 ? (
          <p className="mt-2 text-xs text-[var(--text-muted)]">No match records available yet.</p>
        ) : (
          <div className="mt-3 flex flex-wrap gap-2">
            {matchRows.map((m) => {
              const score = m.bat_balls > 0 ? m.bat_delta_vs_expected : m.bowl_runs_saved;
              const bg =
                score >= 6
                  ? "bg-lime-500/40 border-lime-400/60"
                  : score >= 1
                  ? "bg-lime-500/20 border-lime-500/40"
                  : score <= -6
                  ? "bg-rose-500/40 border-rose-400/60"
                  : score <= -1
                  ? "bg-rose-500/20 border-rose-500/40"
                  : "bg-slate-800 border-slate-700";
              return (
                <div
                  key={m.match_id}
                  title={`${m.match_date || "Match"} vs ${m.opponent_team} | Bat: ${m.bat_runs}(${m.bat_balls}) | Bowl: ${m.bowl_wickets}/${m.bowl_runs} | Delta: ${score >= 0 ? "+" : ""}${score}`}
                  className={`flex min-w-[74px] flex-col rounded border px-2 py-1.5 text-center font-mono text-[10px] ${bg}`}
                >
                  <span className="text-[var(--text-muted)]">
                    {m.match_date ? m.match_date.slice(5) : "Match"}
                  </span>
                  <span className="font-semibold text-[var(--text-primary)]">
                    {score >= 0 ? `+${score}` : score}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
