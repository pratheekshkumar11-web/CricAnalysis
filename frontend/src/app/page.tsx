"use client";

import React from "react";
import Link from "next/link";
import {
  CheckCircle2,
  Database,
  HardDrive,
  RefreshCw,
  Server,
  ShieldAlert,
} from "lucide-react";
import { EmptyState, ErrorState, LoadingState, StatusBadge } from "@/components/StatusStates";
import { useSystemData } from "@/hooks/useSystemData";

export default function OverviewPage() {
  const { health, overview, loading, error, refresh } = useSystemData();

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 border-b border-[var(--border-subtle)] pb-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Platform Overview
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Live infrastructure diagnostics, PostgreSQL record counts, and phase readiness.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void refresh()}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-elevated)] disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh Status</span>
        </button>
      </div>

      {loading && !health && <LoadingState />}

      {error && (
        <ErrorState
          title="Cannot Reach FastAPI Backend"
          message={`${error}. Verify the backend server is running and NEXT_PUBLIC_API_URL points to it.`}
          onRetry={() => void refresh()}
        />
      )}

      {health && (
        <section aria-label="Infrastructure Diagnostics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                API Service
              </span>
              <Server className="h-4 w-4 text-[var(--accent-cyan)]" />
            </div>
            <div className="mt-2 flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-[var(--accent-lime)]" />
              <span className="text-lg font-semibold capitalize text-[var(--text-primary)]">
                {health.status}
              </span>
            </div>
            <p className="mt-1 font-mono text-xs text-[var(--text-muted)]">
              v{health.version} ({health.environment})
            </p>
          </div>

          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                PostgreSQL
              </span>
              <Database className="h-4 w-4 text-[var(--accent-cyan)]" />
            </div>
            <div className="mt-2 flex items-center gap-2">
              {health.database.connected ? (
                <CheckCircle2 className="h-4 w-4 text-[var(--accent-lime)]" />
              ) : (
                <ShieldAlert className="h-4 w-4 text-[var(--accent-amber)]" />
              )}
              <span className="text-lg font-semibold text-[var(--text-primary)]">
                {health.database.connected ? "Connected" : "Offline"}
              </span>
            </div>
            <p className="mt-1 truncate text-xs text-[var(--text-muted)]">
              {health.database.connected
                ? health.database.engine
                : health.database.detail || "Start PostgreSQL and run Alembic migrations."}
            </p>
          </div>

          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                DuckDB Lakehouse
              </span>
              <HardDrive className="h-4 w-4 text-[var(--accent-cyan)]" />
            </div>
            <div className="mt-2 flex items-center gap-2">
              {health.lakehouse.ready ? (
                <CheckCircle2 className="h-4 w-4 text-[var(--accent-lime)]" />
              ) : (
                <ShieldAlert className="h-4 w-4 text-[var(--accent-amber)]" />
              )}
              <span className="text-lg font-semibold text-[var(--text-primary)]">
                {health.lakehouse.ready ? "Ready" : "Unavailable"}
              </span>
            </div>
            <p className="mt-1 font-mono text-xs tabular-nums text-[var(--text-muted)]">
              {health.lakehouse.parquet_files} Parquet partition(s)
            </p>
          </div>

          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium uppercase tracking-wider text-[var(--text-muted)]">
                Analytical Mode
              </span>
            </div>
            <div className="mt-2 text-lg font-semibold text-[var(--text-primary)]">
              Foundation Only
            </div>
            <p className="mt-1 text-xs text-[var(--text-muted)]">
              Zero fabricated stats; real ingestion begins in Phase 2.
            </p>
          </div>
        </section>
      )}

      {overview && !overview.database_connected && (
        <ErrorState
          title="PostgreSQL Not Connected"
          message={
            overview.database_error ||
            "Database counts cannot be queried until PostgreSQL is running and migrations are applied."
          }
          onRetry={() => void refresh()}
        />
      )}

      {overview && (
        <>
          <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Live Database Inventory
              </h2>
              <span className="font-mono text-xs text-[var(--text-muted)]">
                Source: PostgreSQL
              </span>
            </div>

            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                { label: "Players", value: overview.counts.players },
                { label: "Matches", value: overview.counts.matches },
                { label: "Competitions", value: overview.counts.competitions },
                { label: "Seasons", value: overview.counts.seasons },
                { label: "Teams", value: overview.counts.teams },
                { label: "Deliveries", value: overview.counts.deliveries },
                { label: "Ingestion Jobs", value: overview.counts.ingestion_jobs },
                { label: "Organizations", value: overview.counts.organizations },
              ].map((stat) => (
                <div
                  key={stat.label}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3.5 py-3"
                >
                  <div className="text-xs text-[var(--text-muted)]">{stat.label}</div>
                  <div className="mt-1 font-mono text-xl font-semibold tabular-nums text-[var(--text-primary)]">
                    {overview.database_connected ? stat.value.toLocaleString() : "—"}
                  </div>
                </div>
              ))}
            </div>
          </section>

          {overview.database_connected && overview.counts.matches === 0 && (
            <EmptyState
              badge="Awaiting Data Ingestion"
              title="No Cricket Datasets Imported Yet"
              description="The PostgreSQL schema and DuckDB lakehouse are initialized and ready. Historical match, delivery, and auction datasets will be ingested and validated in Phase 2."
            />
          )}

          <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              Platform Module Roadmap
            </h2>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] text-xs uppercase tracking-wider text-[var(--text-muted)]">
                    <th className="py-2.5 pr-4 font-medium">Module</th>
                    <th className="py-2.5 pr-4 font-medium">Phase</th>
                    <th className="py-2.5 pr-4 font-medium">Status</th>
                    <th className="py-2.5 font-medium">Responsibility</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {overview.modules.map((mod) => (
                    <tr key={mod.key} className="hover:bg-[var(--bg-surface-elevated)]">
                      <td className="py-3 pr-4 font-medium">
                        <Link
                          href={mod.route}
                          className="text-[var(--accent-cyan)] hover:underline"
                        >
                          {mod.name}
                        </Link>
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs tabular-nums text-[var(--text-secondary)]">
                        Phase {mod.phase}
                      </td>
                      <td className="py-3 pr-4">
                        <StatusBadge status={mod.status} />
                      </td>
                      <td className="py-3 text-[var(--text-secondary)]">{mod.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
