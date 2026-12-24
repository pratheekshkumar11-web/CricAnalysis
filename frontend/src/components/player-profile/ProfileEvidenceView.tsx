"use client";

import React from "react";
import { Database, ShieldAlert } from "lucide-react";
import { PlayerReliabilityPanel } from "@/components/PlayerReliabilityPanel";
import type { PlayerIntelligenceDetail } from "@/types/analytics";

export function ProfileEvidenceView({
  detail,
  formatCode,
}: {
  detail: PlayerIntelligenceDetail;
  formatCode: string;
}) {
  const ev = detail.evidence_view;
  const matches = detail.match_by_match ?? [];

  return (
    <div className="space-y-5">
      {/* Coverage & Sample Summary */}
      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <div className="flex items-center gap-2">
          <Database className="h-4 w-4 text-[var(--accent-cyan)]" />
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Evidence Coverage &amp; Sample Sizes
          </h3>
        </div>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
            <div className="text-[10px] uppercase text-[var(--text-muted)]">Matches</div>
            <div className="mt-0.5 font-mono text-lg font-semibold">{ev?.total_matches ?? 0}</div>
          </div>
          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
            <div className="text-[10px] uppercase text-[var(--text-muted)]">Batting Balls</div>
            <div className="mt-0.5 font-mono text-lg font-semibold">{ev?.batting_balls ?? 0}</div>
          </div>
          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
            <div className="text-[10px] uppercase text-[var(--text-muted)]">Bowling Balls</div>
            <div className="mt-0.5 font-mono text-lg font-semibold">
              {ev?.bowling_legal_balls ?? 0}
            </div>
          </div>
          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
            <div className="text-[10px] uppercase text-[var(--text-muted)]">HP Samples (Bat / Bowl)</div>
            <div className="mt-0.5 font-mono text-lg font-semibold">
              {ev?.high_pressure_batting_balls ?? 0} / {ev?.high_pressure_bowling_balls ?? 0}
            </div>
          </div>
          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
            <div className="text-[10px] uppercase text-[var(--text-muted)]">State Coverage</div>
            <div className="mt-0.5 font-mono text-lg font-semibold text-lime-400">
              {ev?.data_coverage_pct ?? 0}%
            </div>
          </div>
        </div>
      </section>

      {/* Empirical Bayes Reliability Panel */}
      <PlayerReliabilityPanel playerId={detail.player.id} formatCode={formatCode || "ALL"} />

      {/* Data Sources & Model Version Status */}
      <section className="grid gap-5 lg:grid-cols-2">
        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Contributing Data Sources
          </h3>
          {!ev || ev.data_sources.length === 0 ? (
            <p className="mt-2 text-xs text-[var(--text-muted)]">No sources recorded.</p>
          ) : (
            <ul className="mt-3 space-y-2 text-xs">
              {ev.data_sources.map((s) => (
                <li
                  key={s.name}
                  className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2"
                >
                  <div>
                    <div className="font-medium text-[var(--text-primary)]">{s.name}</div>
                    <div className="text-[11px] text-[var(--text-muted)]">
                      {s.provider} · License: {s.license_terms}
                    </div>
                  </div>
                  <span className="font-mono text-[11px] text-[var(--accent-cyan)]">
                    {s.deliveries} deliveries
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Model Predictions &amp; Version Status
          </h3>
          {!ev || ev.ml_models.length === 0 ? (
            <div className="mt-3 flex items-start gap-2 rounded-md border border-amber-500/35 bg-amber-500/10 p-3 text-xs text-[var(--text-primary)]">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
              <div>
                <div className="font-semibold text-amber-300">
                  ML Status: {ev?.ml_predictions_status ?? "AWAITING_DATA"}
                </div>
                <p className="mt-0.5 text-[var(--text-secondary)]">
                  No approved ML models are deployed yet. Expected-value deltas displayed in Analytical View use transparent Phase 4 non-ML contextual baselines.
                </p>
              </div>
            </div>
          ) : (
            <ul className="mt-3 space-y-2 text-xs">
              {ev.ml_models.map((m) => (
                <li
                  key={`${m.model_name}-${m.model_version}`}
                  className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2"
                >
                  <div>
                    <div className="font-medium text-[var(--text-primary)]">{m.task_name}</div>
                    <div className="font-mono text-[10px] text-[var(--text-muted)]">
                      {m.algorithm} · v{m.model_version} (features v{m.feature_version})
                    </div>
                  </div>
                  <span className="rounded bg-lime-500/15 px-1.5 py-0.5 font-mono text-[10px] text-lime-400">
                    APPROVED
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {/* Contributing Matches Table */}
      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
          Contributing Matches ({matches.length})
        </h3>
        {matches.length === 0 ? (
          <p className="mt-2 text-xs text-[var(--text-muted)]">No contributing matches found.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[760px] border-collapse text-left text-xs tabular-nums">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                  <th className="py-2 pr-3 font-medium">Date</th>
                  <th className="py-2 pr-3 font-medium">Competition / Season</th>
                  <th className="py-2 pr-3 font-medium">Format</th>
                  <th className="py-2 pr-3 font-medium">Opponent</th>
                  <th className="py-2 pr-3 text-right font-medium">Bat</th>
                  <th className="py-2 pr-3 text-right font-medium">Bowl</th>
                  <th className="py-2 pr-3 text-right font-medium">HP Balls</th>
                  <th className="py-2 font-medium">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {matches.map((m) => (
                  <tr key={m.match_id}>
                    <td className="py-2 pr-3 font-mono">{m.match_date || "—"}</td>
                    <td className="py-2 pr-3">
                      {m.competition_name} ({m.season_label})
                    </td>
                    <td className="py-2 pr-3 font-mono">{m.format_code}</td>
                    <td className="py-2 pr-3">{m.opponent_team}</td>
                    <td className="py-2 pr-3 text-right font-mono">
                      {m.bat_balls > 0 ? `${m.bat_runs} (${m.bat_balls})` : "—"}
                    </td>
                    <td className="py-2 pr-3 text-right font-mono">
                      {m.bowl_legal_balls > 0 ? `${m.bowl_wickets}/${m.bowl_runs} (${m.bowl_overs})` : "—"}
                    </td>
                    <td className="py-2 pr-3 text-right font-mono">
                      {m.bat_hp_balls + m.bowl_hp_balls}
                    </td>
                    <td className="py-2 text-[11px] text-[var(--text-muted)]">{m.source_name}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
