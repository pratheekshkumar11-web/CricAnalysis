"use client";

import React from "react";
import { AlertTriangle, Inbox, Loader2, RefreshCw } from "lucide-react";

export function LoadingState({ label = "Loading live system status..." }: { label?: string }) {
  return (
    <div
      role="status"
      className="flex items-center gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-sm text-[var(--text-secondary)]"
    >
      <Loader2 className="h-4 w-4 animate-spin text-[var(--accent-cyan)]" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorState({
  title = "Backend Connection Unavailable",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-5 text-sm"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
          <div>
            <h2 className="font-semibold text-[var(--text-primary)]">{title}</h2>
            <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
              {message}
            </p>
          </div>
        </div>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-surface-elevated)]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        )}
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  badge,
}: {
  title: string;
  description: string;
  badge?: string;
}) {
  return (
    <div className="rounded-lg border border-dashed border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center">
      <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-[var(--accent-cyan-soft)] text-[var(--accent-cyan)]">
        <Inbox className="h-5 w-5" />
      </div>
      {badge && (
        <span className="mt-3 inline-block rounded bg-[var(--accent-lime-soft)] px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-[var(--accent-lime)]">
          {badge}
        </span>
      )}
      <h3 className="mt-2 text-base font-semibold text-[var(--text-primary)]">{title}</h3>
      <p className="mx-auto mt-1.5 max-w-xl text-sm text-[var(--text-secondary)]">
        {description}
      </p>
    </div>
  );
}

export function StatusBadge({
  status,
}: {
  status: "active" | "foundation_ready" | "planned";
}) {
  if (status === "active") {
    return (
      <span className="inline-flex items-center rounded bg-[var(--accent-lime-soft)] px-2 py-0.5 text-xs font-semibold text-[var(--accent-lime)]">
        Active
      </span>
    );
  }
  if (status === "foundation_ready") {
    return (
      <span className="inline-flex items-center rounded bg-[var(--accent-cyan-soft)] px-2 py-0.5 text-xs font-semibold text-[var(--accent-cyan)]">
        Schema Ready
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded bg-slate-500/15 px-2 py-0.5 text-xs font-medium text-[var(--text-muted)]">
      Planned
    </span>
  );
}
