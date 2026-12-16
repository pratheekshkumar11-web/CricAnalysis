"use client";

import React from "react";
import { ErrorState, LoadingState } from "@/components/StatusStates";
import { useSystemData } from "@/hooks/useSystemData";

export default function DataManagementPage() {
  const { overview, loading, error, refresh } = useSystemData();

  return (
    <div className="space-y-6">
      <div className="border-b border-[var(--border-subtle)] pb-4">
        <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
          Foundation Ready — Ingestion Pipeline in Phase 2
        </span>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
          Data Management
        </h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Multi-format dataset ingestion, schema detection, validation quarantine, and player identity resolution.
        </p>
      </div>

      {loading && <LoadingState />}
      {error && <ErrorState message={error} onRetry={() => void refresh()} />}

      {overview && (
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="text-xs uppercase tracking-wider text-[var(--text-muted)]">
              Recorded Ingestion Jobs
            </div>
            <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-[var(--text-primary)]">
              {overview.database_connected ? overview.counts.ingestion_jobs : "—"}
            </div>
          </div>
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="text-xs uppercase tracking-wider text-[var(--text-muted)]">
              Supported Upload Formats
            </div>
            <div className="mt-2 text-sm font-medium text-[var(--text-primary)]">
              CSV, XLSX, JSON, ZIP
            </div>
          </div>
          <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="text-xs uppercase tracking-wider text-[var(--text-muted)]">
              Validation Statuses
            </div>
            <div className="mt-2 text-xs text-[var(--text-secondary)]">
              VALIDATED · VALID_WITH_WARNINGS · PARTIAL · QUARANTINED · REJECTED
            </div>
          </div>
        </div>
      )}

      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 text-sm text-[var(--text-secondary)]">
        <h2 className="font-semibold text-[var(--text-primary)]">Phase 2 Activation Plan</h2>
        <p className="mt-1.5 leading-relaxed">
          PostgreSQL tables <code className="font-mono text-xs">data_sources</code> and{" "}
          <code className="font-mono text-xs">ingestion_jobs</code> are migrated. Phase 2 will add
          file upload endpoints, interactive column mapping, scorecard reconciliation checks,
          and canonical player identity resolution.
        </p>
      </section>
    </div>
  );
}
