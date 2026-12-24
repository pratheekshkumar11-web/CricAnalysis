"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, Info, ShieldCheck, User } from "lucide-react";
import type { PlayerIntelligenceDetail } from "@/types/analytics";

export function ProfileQuickView({ detail }: { detail: PlayerIntelligenceDetail }) {
  const batRel = detail.evidence_view?.reliability_summary?.batting as
    | Record<string, number | string | null>
    | null
    | undefined;
  const bowlRel = detail.evidence_view?.reliability_summary?.bowling as
    | Record<string, number | string | null>
    | null
    | undefined;
  const primaryRel = batRel ?? bowlRel;
  const recent = detail.recent_form;
  const insights = detail.strengths_and_weaknesses ?? [];
  const totalMatches = detail.evidence_view?.total_matches ?? Math.max(detail.batting.overall.matches, detail.bowling.overall.matches);
  const bPress = detail.pressure_dashboard?.batter;
  const wPress = detail.pressure_dashboard?.bowler;

  return (
    <div className="space-y-5">
      {/* Verified Identity + Quick KPIs */}
      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-4">
            <div
              className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] text-[var(--text-muted)]"
              title="No verified player image source configured"
            >
              <User className="h-6 w-6" />
            </div>
            <div>
              <h2 className="text-xl font-semibold text-[var(--text-primary)]">
                {detail.player.canonical_name}
              </h2>
              <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
                {detail.player.country || "Country unspecified"} ·{" "}
                {detail.player.primary_role || "Role unspecified"} ·{" "}
                {detail.player.batting_style || "Batting style —"} ·{" "}
                {detail.player.bowling_style || "Bowling style —"}
              </p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-cyan-300">
                  Identity: {detail.player.identity_status}
                </span>
                <span
                  className={`rounded px-2 py-0.5 font-mono text-[10px] ${
                    detail.player.auction_status === "OFFICIAL_POOL"
                      ? "bg-lime-500/15 text-lime-400"
                      : "bg-slate-800 text-slate-400"
                  }`}
                >
                  {detail.player.auction_status === "OFFICIAL_POOL"
                    ? "OFFICIAL AUCTION POOL"
                    : "GLOBAL SCOUTING ONLY"}
                </span>
                {detail.player.teams && detail.player.teams.length > 0 && (
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">
                    Teams: {detail.player.teams.join(", ")}
                  </span>
                )}
              </div>
            </div>
          </div>

          <div className="text-xs text-[var(--text-muted)] sm:text-right">
            <div>Matches analysed</div>
            <div className="font-mono text-2xl font-semibold text-[var(--text-primary)]">
              {totalMatches}
            </div>
            <div className="text-[10px]">Verified image: none configured</div>
          </div>
        </div>

        {/* 4 Quick-View Pillars */}
        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3.5">
            <div className="text-[11px] uppercase text-[var(--text-muted)]">Overall Performance</div>
            <div className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">
              {detail.batting.overall.balls_faced > 0
                ? `${detail.batting.overall.runs}r @ ${detail.batting.overall.strike_rate} SR`
                : "No batting balls"}
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-[var(--text-secondary)]">
              {detail.bowling.overall.legal_balls > 0
                ? `${detail.bowling.overall.wickets}w @ ${detail.bowling.overall.economy_rate} Econ`
                : "No bowling overs"}
            </div>
          </div>

          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3.5">
            <div className="text-[11px] uppercase text-[var(--text-muted)]">
              Recent Form (Last {recent?.matches_window ?? 0}M)
            </div>
            <div className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">
              {recent && recent.balls_faced > 0
                ? `${recent.runs}r (${recent.strike_rate ?? "—"} SR)`
                : recent && recent.wickets >= 0 && detail.bowling.overall.legal_balls > 0
                ? `${recent.wickets}w (${recent.economy ?? "—"} Econ)`
                : "—"}
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-[var(--text-secondary)]">
              vs Exp: {recent ? `${recent.runs_vs_expected >= 0 ? "+" : ""}${recent.runs_vs_expected}` : "—"}
            </div>
          </div>

          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3.5">
            <div className="text-[11px] uppercase text-[var(--text-muted)]">Pressure Performance</div>
            <div className="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--accent-cyan)]">
              {bPress?.high_pressure_balls
                ? `Bat ${bPress.pressure_strike_rate?.toFixed(1)} SR (${bPress.high_pressure_balls}b)`
                : wPress?.pressure_legal_balls
                ? `Bowl ${wPress.pressure_economy?.toFixed(2)} Econ`
                : "Pending BPS/WPS"}
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-[var(--text-secondary)]">
              {wPress?.pressure_legal_balls
                ? `HP Wkts: ${wPress.pressure_wickets} (${wPress.pressure_legal_balls}b)`
                : `HP Innings: ${bPress?.high_pressure_innings ?? 0}`}
            </div>
          </div>

          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3.5">
            <div className="flex items-center gap-1 text-[11px] uppercase text-[var(--text-muted)]">
              <ShieldCheck className="h-3.5 w-3.5 text-amber-300" />
              <span>Evidence Confidence</span>
            </div>
            <div className="mt-1 font-mono text-base font-semibold tabular-nums text-amber-300">
              {primaryRel && typeof primaryRel.evidence_confidence_score === "number"
                ? `${primaryRel.evidence_confidence_score.toFixed(1)} / 100`
                : `${detail.evidence_view?.data_coverage_pct ?? 0}% coverage`}
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-[var(--text-secondary)]">
              {primaryRel
                ? `EB Quality: ${primaryRel.performance_quality_score ?? "—"} · Rel: ${primaryRel.reliability_score ?? "—"}`
                : "Run Compute Reliability in Evidence tab"}
            </div>
          </div>
        </div>
      </section>

      {/* Evidence-Based Strengths & Weaknesses */}
      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Evidence-Based Strengths, Weaknesses &amp; Data Caveats
          </h3>
          <span className="font-mono text-[10px] text-[var(--text-muted)]">
            Minimum sample threshold enforced — zero unsupported claims
          </span>
        </div>

        <div className="mt-3 grid gap-3 md:grid-cols-2">
          {insights.map((item, idx) => {
            const isStr = item.category === "STRENGTH";
            const isWeak = item.category === "WEAKNESS";
            return (
              <div
                key={`${item.title}-${idx}`}
                className={`rounded-md border p-3.5 text-xs ${
                  isStr
                    ? "border-lime-500/35 bg-lime-500/5"
                    : isWeak
                    ? "border-rose-500/35 bg-rose-500/5"
                    : "border-amber-500/35 bg-amber-500/5"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                    {isStr ? (
                      <CheckCircle2 className="h-4 w-4 text-lime-400" />
                    ) : isWeak ? (
                      <AlertTriangle className="h-4 w-4 text-rose-400" />
                    ) : (
                      <Info className="h-4 w-4 text-amber-300" />
                    )}
                    <span>{item.title}</span>
                  </div>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-[var(--accent-cyan)]">
                    {item.metric_label}
                  </span>
                </div>
                <p className="mt-1.5 text-[var(--text-secondary)]">{item.detail}</p>
                <div className="mt-2 font-mono text-[10px] text-[var(--text-muted)]">
                  {item.discipline} · Sample: {item.sample_balls} balls ({item.sample_matches}M) · Confidence:{" "}
                  {item.confidence}
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
