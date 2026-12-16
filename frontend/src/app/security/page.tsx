"use client";

import React from "react";
import { ShieldCheck } from "lucide-react";
import { useSystemData } from "@/hooks/useSystemData";
import { ErrorState, LoadingState } from "@/components/StatusStates";

export default function SecurityCentrePage() {
  const { health, loading, error, refresh } = useSystemData();

  return (
    <div className="space-y-6">
      <div className="border-b border-[var(--border-subtle)] pb-4">
        <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
          Security Baseline Active — Multi-Tenant Hardening in Phase 6
        </span>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
          Security &amp; Privacy Centre
        </h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Environment posture, authentication controls, tenant isolation status, and audit readiness.
        </p>
      </div>

      {loading && <LoadingState />}
      {error && <ErrorState message={error} onRetry={() => void refresh()} />}

      <section className="grid gap-4 md:grid-cols-2">
        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
            <ShieldCheck className="h-4 w-4 text-[var(--accent-lime)]" />
            <span>Phase 1 Active Controls</span>
          </div>
          <ul className="mt-3 space-y-2 text-sm text-[var(--text-secondary)]">
            <li>Environment-isolated secrets via Pydantic Settings &amp; .gitignore</li>
            <li>Argon2id password hashing utility ready in backend security module</li>
            <li>Strict CORS origin allowlist &amp; defensive HTTP security headers</li>
            <li>Parameterized SQLAlchemy queries &amp; sanitized API error responses</li>
            {health && (
              <li className="font-mono text-xs text-[var(--text-muted)]">
                Current runtime environment: {health.environment}
              </li>
            )}
          </ul>
        </div>

        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Scheduled Security Phases (Not Yet Enforced)
          </h2>
          <ul className="mt-3 space-y-2 text-sm text-[var(--text-secondary)]">
            <li>JWT session issuance, refresh rotation, and instant session revocation</li>
            <li>TOTP Multi-Factor Authentication (MFA) for franchise &amp; admin roles</li>
            <li>PostgreSQL Row-Level Security (RLS) enforcement &amp; cross-tenant tests</li>
            <li>Append-only audit log explorer &amp; OWASP ZAP / ASVS verification</li>
          </ul>
        </div>
      </section>
    </div>
  );
}
