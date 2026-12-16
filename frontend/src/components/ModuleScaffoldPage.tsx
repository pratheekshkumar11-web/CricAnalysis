"use client";

import React from "react";
import { EmptyState } from "@/components/StatusStates";

interface ModuleScaffoldProps {
  title: string;
  subtitle: string;
  targetPhase: number;
  capabilities: string[];
  emptyTitle: string;
  emptyDescription: string;
}

export function ModuleScaffoldPage({
  title,
  subtitle,
  targetPhase,
  capabilities,
  emptyTitle,
  emptyDescription,
}: ModuleScaffoldProps) {
  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-2 border-b border-[var(--border-subtle)] pb-4 sm:flex-row sm:items-end">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
            Scheduled for Phase {targetPhase}
          </span>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            {title}
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">{subtitle}</p>
        </div>
      </div>

      <EmptyState
        title={emptyTitle}
        description={emptyDescription}
        badge={`Phase ${targetPhase} Module`}
      />

      <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
          Verified Capabilities Planned Here
        </h2>
        <ul className="mt-3 grid gap-2.5 sm:grid-cols-2">
          {capabilities.map((item) => (
            <li
              key={item}
              className="flex items-start gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2.5 text-sm text-[var(--text-secondary)]"
            >
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--accent-cyan)]" />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
