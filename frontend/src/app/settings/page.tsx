"use client";

import React from "react";
import { API_BASE_URL } from "@/lib/api";
import { useTheme } from "@/hooks/useTheme";
import { useSystemData } from "@/hooks/useSystemData";

export default function SettingsPage() {
  const { theme, setSpecificTheme } = useTheme();
  const { health, refresh, loading } = useSystemData();

  return (
    <div className="space-y-6">
      <div className="border-b border-[var(--border-subtle)] pb-4">
        <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
          Settings
        </h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Workspace appearance and verified API connection configuration.
        </p>
      </div>

      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
          Interface Theme
        </h2>
        <div className="mt-3 flex gap-3">
          <button
            type="button"
            onClick={() => setSpecificTheme("dark")}
            className={`rounded-md border px-4 py-2 text-sm font-medium ${
              theme === "dark"
                ? "border-[var(--accent-cyan)] bg-[var(--accent-cyan-soft)] text-[var(--text-primary)]"
                : "border-[var(--border-subtle)] text-[var(--text-secondary)]"
            }`}
          >
            Dark Navy (Default)
          </button>
          <button
            type="button"
            onClick={() => setSpecificTheme("light")}
            className={`rounded-md border px-4 py-2 text-sm font-medium ${
              theme === "light"
                ? "border-[var(--accent-cyan)] bg-[var(--accent-cyan-soft)] text-[var(--text-primary)]"
                : "border-[var(--border-subtle)] text-[var(--text-secondary)]"
            }`}
          >
            Light Editorial
          </button>
        </div>
      </section>

      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Backend Endpoint Diagnostics
          </h2>
          <button
            type="button"
            onClick={() => void refresh()}
            disabled={loading}
            className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--bg-surface-elevated)]"
          >
            Test Connection
          </button>
        </div>
        <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
            <dt className="text-xs text-[var(--text-muted)]">Configured API Base URL</dt>
            <dd className="mt-1 font-mono text-xs text-[var(--text-primary)]">{API_BASE_URL}</dd>
          </div>
          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
            <dt className="text-xs text-[var(--text-muted)]">Reported Backend Status</dt>
            <dd className="mt-1 font-mono text-xs text-[var(--text-primary)]">
              {health ? `${health.status} (${health.version})` : "Not connected"}
            </dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
