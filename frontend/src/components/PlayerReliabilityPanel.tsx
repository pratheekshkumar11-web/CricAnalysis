"use client";

import React, { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { computeReliability, fetchPlayerReliability } from "@/services/mlService";
import type { PlayerReliabilityProfile, PlayerReliabilitySummary } from "@/types/ml";

function DisciplineCard({ title, profile }: { title: string; profile: PlayerReliabilityProfile }) {
  return (
    <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3.5 text-xs">
      <div className="flex items-center justify-between">
        <span className="font-semibold text-[var(--text-primary)]">{title}</span>
        <span className="font-mono text-[10px] text-[var(--text-muted)]">
          n={profile.sample_size_n} balls · {profile.matches_count} matches · k={profile.shrinkage_k}
        </span>
      </div>
      <div className="mt-3 grid grid-cols-3 gap-2">
        <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
          <div className="text-[10px] uppercase text-[var(--text-muted)]">Quality (EB)</div>
          <div className="mt-0.5 font-mono text-base font-semibold text-[var(--accent-cyan)]">
            {profile.performance_quality_score?.toFixed(1) ?? "—"}
          </div>
        </div>
        <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
          <div className="text-[10px] uppercase text-[var(--text-muted)]">Reliability</div>
          <div className="mt-0.5 font-mono text-base font-semibold text-lime-400">
            {profile.reliability_score?.toFixed(1) ?? "—"}
          </div>
        </div>
        <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
          <div className="text-[10px] uppercase text-[var(--text-muted)]">Confidence</div>
          <div className="mt-0.5 font-mono text-base font-semibold text-amber-300">
            {profile.evidence_confidence_score.toFixed(1)}
          </div>
        </div>
      </div>
      <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 font-mono text-[11px] text-[var(--text-secondary)]">
        <span>95% CI: [{profile.ci_lower}, {profile.ci_upper}]</span>
        <span>Raw: {profile.raw_score}</span>
        <span>Baseline: {profile.baseline_score}</span>
        <span>HP Balls: {profile.high_pressure_balls}</span>
        <span>Method: {profile.shrinkage_method}</span>
      </div>
    </div>
  );
}

export function PlayerReliabilityPanel({
  playerId,
  formatCode,
}: {
  playerId: string;
  formatCode: string;
}) {
  const [summary, setSummary] = useState<PlayerReliabilitySummary | null>(null);
  const [computing, setComputing] = useState(false);

  useEffect(() => {
    let active = true;
    fetchPlayerReliability(playerId, formatCode)
      .then((res) => {
        if (active) setSummary(res);
      })
      .catch(() => {
        if (active) setSummary(null);
      });
    return () => {
      active = false;
    };
  }, [playerId, formatCode]);

  const handleCompute = async () => {
    setComputing(true);
    try {
      await computeReliability(formatCode);
      const res = await fetchPlayerReliability(playerId, formatCode);
      setSummary(res);
    } catch {
      // Leave panel empty if endpoint unavailable
    } finally {
      setComputing(false);
    }
  };

  return (
    <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-[var(--accent-cyan)]" />
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">
            Phase 5 — Reliability &amp; Evidence Confidence (Empirical Bayes)
          </h3>
        </div>
        <button
          type="button"
          disabled={computing}
          onClick={() => void handleCompute()}
          className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-primary)] hover:bg-slate-800 disabled:opacity-50"
        >
          {computing ? "Computing..." : "Compute Reliability"}
        </button>
      </div>

      {!summary || (!summary.batting && !summary.bowling) ? (
        <p className="mt-2 text-xs text-[var(--text-secondary)]">
          No reliability profile persisted yet for this format. Click <strong>Compute Reliability</strong> to run Empirical Bayes shrinkage (separating performance quality, consistency, and evidence confidence).
        </p>
      ) : (
        <div className="mt-3 grid gap-3 lg:grid-cols-2">
          {summary.batting && <DisciplineCard title="Batting Reliability" profile={summary.batting} />}
          {summary.bowling && <DisciplineCard title="Bowling Reliability" profile={summary.bowling} />}
        </div>
      )}
    </section>
  );
}
