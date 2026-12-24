"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, BrainCircuit, CheckCircle2, Play, RefreshCw, ShieldAlert } from "lucide-react";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusStates";
import {
  computeReliability,
  fetchArchetypes,
  fetchMLDataAudit,
  fetchModelRegistry,
  fetchTrainingRuns,
  reviewModel,
  triggerMLTraining,
} from "@/services/mlService";
import type {
  ArchetypesResponse,
  DataAuditResult,
  ModelRegistryItem,
  TrainingRunItem,
} from "@/types/ml";

function formatPrimaryMetric(model: ModelRegistryItem): string {
  const val = model.metrics?.validation as Record<string, unknown> | undefined;
  if (val && typeof val.rmse === "number") return `Val RMSE ${val.rmse.toFixed(4)}`;
  if (val && typeof val.brier_score === "number") {
    const auc = typeof val.roc_auc === "number" ? ` / AUC ${val.roc_auc.toFixed(3)}` : "";
    return `Brier ${val.brier_score.toFixed(4)}${auc}`;
  }
  const sil = model.metrics?.silhouette_score;
  if (typeof sil === "number") return `Silhouette ${sil.toFixed(3)}`;
  const anom = model.metrics?.anomalies_flagged;
  if (typeof anom === "number") return `${anom} anomalies`;
  return "—";
}

export function MLStudioWorkspace() {
  const [audit, setAudit] = useState<DataAuditResult | null>(null);
  const [runs, setRuns] = useState<TrainingRunItem[]>([]);
  const [models, setModels] = useState<ModelRegistryItem[]>([]);
  const [archetypes, setArchetypes] = useState<ArchetypesResponse | null>(null);
  const [selectedModel, setSelectedModel] = useState<ModelRegistryItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [a, r, m, ar] = await Promise.all([
        fetchMLDataAudit(),
        fetchTrainingRuns(),
        fetchModelRegistry(),
        fetchArchetypes(),
      ]);
      setAudit(a);
      setRuns(r);
      setModels(m);
      setArchetypes(ar);
      if (m.length > 0 && !selectedModel) {
        setSelectedModel(m.find((x) => x.is_selected) ?? m[0]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load ML studio status.");
    } finally {
      setLoading(false);
    }
  }, [selectedModel]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleTrain = async () => {
    setBusy(true);
    setError(null);
    setStatusMsg(null);
    try {
      const run = await triggerMLTraining();
      setStatusMsg(
        run.pipeline_status === "AWAITING_DATA"
          ? `Audit run ${run.run_code} recorded as AWAITING_DATA — insufficient validated real matches/deliveries to train without fabricating results.`
          : `Training run ${run.run_code} finished (${run.pipeline_status}). Review validated candidate models before approving.`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Training run failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleComputeReliability = async () => {
    setBusy(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await computeReliability("ALL");
      setStatusMsg(
        `Empirical Bayes reliability computed: ${res.batting_profiles_computed} batting and ${res.bowling_profiles_computed} bowling profiles (v${res.calculation_version}).`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reliability computation failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleReview = async (id: string, action: "APPROVE" | "REJECT") => {
    setBusy(true);
    setError(null);
    try {
      const updated = await reviewModel(id, action);
      setStatusMsg(`Model ${updated.model_name} marked ${updated.approval_status}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Model review action failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 border-b border-[var(--border-subtle)] pb-4 sm:flex-row sm:items-center">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
            Phase 5 — Machine Learning &amp; Player Reliability Engine
          </span>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            ML Studio &amp; Model Registry
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Leakage-safe chronological training pipeline, 10-algorithm evaluation registry, TreeSHAP explainability, K-Means archetypes, and Isolation Forest anomalies.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleComputeReliability()}
            className="inline-flex items-center gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-elevated)] disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 text-[var(--accent-cyan)] ${busy ? "animate-spin" : ""}`} />
            <span>Recompute Reliability</span>
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleTrain()}
            className="inline-flex items-center gap-2 rounded-md bg-cyan-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-cyan-500 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            <span>{busy ? "Running..." : "Audit & Run Training"}</span>
          </button>
        </div>
      </div>

      {statusMsg && (
        <div className="rounded-md border border-cyan-500/40 bg-cyan-500/10 px-4 py-2.5 text-xs text-[var(--text-primary)]">
          {statusMsg}
        </div>
      )}

      {loading && <LoadingState label="Auditing real database ML readiness..." />}
      {error && <ErrorState message={error} onRetry={() => void loadAll()} />}

      {!loading && audit && (
        <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              {audit.ready_for_training ? (
                <CheckCircle2 className="h-5 w-5 text-lime-400" />
              ) : (
                <AlertTriangle className="h-5 w-5 text-amber-400" />
              )}
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                Data Readiness Audit — Status:{" "}
                <span className={audit.ready_for_training ? "text-lime-400" : "text-amber-400"}>
                  {audit.status}
                </span>
              </h2>
            </div>
            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-300">
              Identity Verified: {audit.verified_identity_pct.toFixed(1)}%
            </span>
          </div>

          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
              <div className="text-[11px] uppercase text-[var(--text-muted)]">Matches</div>
              <div className="mt-1 font-mono text-lg font-semibold text-[var(--text-primary)]">
                {audit.total_matches}
                <span className="ml-1 text-xs font-normal text-[var(--text-muted)]">
                  / {audit.thresholds.min_matches ?? 15} min
                </span>
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
              <div className="text-[11px] uppercase text-[var(--text-muted)]">Deliveries</div>
              <div className="mt-1 font-mono text-lg font-semibold text-[var(--text-primary)]">
                {audit.total_deliveries}
                <span className="ml-1 text-xs font-normal text-[var(--text-muted)]">
                  / {audit.thresholds.min_deliveries ?? 1000} min
                </span>
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
              <div className="text-[11px] uppercase text-[var(--text-muted)]">Seasons</div>
              <div className="mt-1 font-mono text-lg font-semibold text-[var(--text-primary)]">
                {audit.total_seasons}
                <span className="ml-1 text-xs font-normal text-[var(--text-muted)]">
                  / {audit.thresholds.min_seasons ?? 2} min
                </span>
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
              <div className="text-[11px] uppercase text-[var(--text-muted)]">Unique Batters</div>
              <div className="mt-1 font-mono text-lg font-semibold text-[var(--text-primary)]">
                {audit.unique_batters}
              </div>
            </div>
            <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
              <div className="text-[11px] uppercase text-[var(--text-muted)]">Unique Bowlers</div>
              <div className="mt-1 font-mono text-lg font-semibold text-[var(--text-primary)]">
                {audit.unique_bowlers}
              </div>
            </div>
          </div>

          {audit.reasons.length > 0 && (
            <div className="mt-4 rounded-md border border-amber-500/35 bg-amber-500/10 p-3 text-xs text-[var(--text-primary)]">
              <div className="font-semibold text-amber-300">
                Training gated honestly to prevent fake accuracy:
              </div>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                {audit.reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      {/* Model Registry */}
      <section className="space-y-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <div className="flex items-center gap-2">
          <BrainCircuit className="h-4 w-4 text-[var(--accent-cyan)]" />
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Model Registry ({models.length} candidates recorded)
          </h2>
        </div>

        {models.length === 0 ? (
          <EmptyState
            title="No ML Models Registered Yet"
            description="Once sufficient multi-season validated cricket data is ingested and audited, click Audit & Run Training to evaluate all 10 candidate algorithms without fabricating metrics."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] text-left text-xs">
              <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                <tr>
                  <th className="py-2 pr-3 font-medium">Domain / Task</th>
                  <th className="py-2 pr-3 font-medium">Algorithm</th>
                  <th className="py-2 pr-3 font-medium">Version</th>
                  <th className="py-2 pr-3 font-medium">Validation</th>
                  <th className="py-2 pr-3 font-medium">Status</th>
                  <th className="py-2 pr-3 font-medium">Approval</th>
                  <th className="py-2 font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {models.map((m) => (
                  <tr
                    key={m.id}
                    className={`cursor-pointer hover:bg-[var(--bg-surface-elevated)] ${
                      selectedModel?.id === m.id ? "bg-[var(--bg-surface-elevated)]" : ""
                    }`}
                    onClick={() => setSelectedModel(m)}
                  >
                    <td className="py-2 pr-3">
                      <span className="font-mono text-[10px] text-[var(--accent-cyan)]">
                        {m.task_domain}
                      </span>
                      <div className="font-medium text-[var(--text-primary)]">{m.task_name}</div>
                    </td>
                    <td className="py-2 pr-3 text-[var(--text-primary)]">{m.algorithm}</td>
                    <td className="py-2 pr-3 font-mono text-[var(--text-muted)]">{m.model_version}</td>
                    <td className="py-2 pr-3 font-mono text-[var(--text-secondary)]">
                      {formatPrimaryMetric(m)}
                    </td>
                    <td className="py-2 pr-3">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-mono ${
                          m.model_status === "VALIDATED"
                            ? "bg-lime-500/15 text-lime-400"
                            : "bg-slate-700/70 text-slate-300"
                        }`}
                      >
                        {m.model_status}
                      </span>
                    </td>
                    <td className="py-2 pr-3 font-mono text-[10px] text-[var(--text-secondary)]">
                      {m.approval_status}
                    </td>
                    <td className="py-2">
                      {m.model_status === "VALIDATED" && m.approval_status !== "APPROVED" ? (
                        <div className="flex gap-1.5" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void handleReview(m.id, "APPROVE")}
                            className="rounded bg-lime-600/80 px-2 py-0.5 text-[10px] font-medium text-white hover:bg-lime-500"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void handleReview(m.id, "REJECT")}
                            className="rounded bg-rose-600/80 px-2 py-0.5 text-[10px] font-medium text-white hover:bg-rose-500"
                          >
                            Reject
                          </button>
                        </div>
                      ) : (
                        <span className="text-[10px] text-[var(--text-muted)]">
                          {m.rejection_reason ? "Rejected" : "Reviewed"}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {selectedModel && (
          <div className="mt-4 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold text-[var(--text-primary)]">
                Explainability — {selectedModel.model_name} ({selectedModel.feature_importance?.method || "N/A"})
              </h3>
              <span className="font-mono text-[10px] text-[var(--text-muted)]">
                Ref: {selectedModel.training_data_reference}
              </span>
            </div>
            <p className="mt-1 flex items-center gap-1.5 text-[11px] text-amber-300">
              <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
              <span>
                {selectedModel.feature_importance?.disclaimer ||
                  "Feature attributions explain predictions mathematically and do NOT prove causation."}
              </span>
            </p>
            {selectedModel.rejection_reason && (
              <p className="mt-2 text-[var(--text-secondary)]">
                <strong>Rejection reason:</strong> {selectedModel.rejection_reason}
              </p>
            )}
            {(selectedModel.feature_importance?.features?.length ?? 0) > 0 && (
              <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {selectedModel.feature_importance.features!.slice(0, 9).map((f) => (
                  <div
                    key={f.feature}
                    className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5"
                  >
                    <span className="truncate font-mono text-[11px] text-[var(--text-primary)]">
                      {f.feature}
                    </span>
                    <span className="ml-2 font-mono text-[11px] text-[var(--accent-cyan)]">
                      {typeof f.importance === "number" ? f.importance.toFixed(4) : "—"}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Archetypes, Anomalies & Audit Runs */}
      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            K-Means Archetypes &amp; Isolation Forest Anomalies
          </h2>
          {!archetypes || archetypes.items.length === 0 ? (
            <p className="mt-2 text-xs text-[var(--text-secondary)]">
              {archetypes?.message || "Awaiting sufficient real player data before clustering."}
            </p>
          ) : (
            <ul className="mt-3 space-y-2 text-xs">
              {archetypes.items.slice(0, 8).map((item) => (
                <li
                  key={item.id}
                  className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2"
                >
                  <div>
                    <div className="font-medium text-[var(--text-primary)]">
                      {item.canonical_name || item.player_id}
                    </div>
                    <div className="text-[11px] text-[var(--text-muted)]">
                      {item.discipline} · {item.archetype_label}
                    </div>
                  </div>
                  {item.is_anomaly && (
                    <span className="rounded bg-amber-500/20 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">
                      ANOMALY ({item.anomaly_score?.toFixed(2)})
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Training &amp; Audit History ({runs.length})
          </h2>
          {runs.length === 0 ? (
            <p className="mt-2 text-xs text-[var(--text-secondary)]">
              No training or readiness audit runs recorded yet.
            </p>
          ) : (
            <ul className="mt-3 space-y-2 text-xs">
              {runs.slice(0, 6).map((r) => (
                <li
                  key={r.id}
                  className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[11px] text-[var(--text-primary)]">
                      {r.run_code}
                    </span>
                    <span
                      className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
                        r.pipeline_status === "COMPLETED"
                          ? "bg-lime-500/15 text-lime-400"
                          : "bg-amber-500/15 text-amber-300"
                      }`}
                    >
                      {r.pipeline_status}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-[var(--text-muted)]">
                    {r.data_origin} · {r.format_scope} · {r.notes}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </div>
  );
}
