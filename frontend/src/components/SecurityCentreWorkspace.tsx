"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileLock2,
  KeyRound,
  LogOut,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Upload,
  Users,
} from "lucide-react";
import { ApiClientError, API_BASE_URL, AUTH_STORAGE_KEY } from "@/lib/api";
import {
  confirmPasswordReset,
  createPrivateNote,
  createSignedFileDownloadUrl,
  deleteConfidentialFile,
  disableMfa,
  enableMfa,
  fetchAuditLogs,
  fetchConfidentialFiles,
  fetchMe,
  fetchMembers,
  fetchPrivateNotes,
  fetchSecurityStatus,
  fetchSessions,
  hasStoredAuthSession,
  inviteMember,
  loginAccount,
  logoutAccount,
  registerAccount,
  requestPasswordReset,
  revokeSession,
  runAiConfidentialityCheck,
  setupMfa,
  switchOrganization,
  updateMemberRole,
  uploadConfidentialFile,
} from "@/services/securityService";
import type {
  AuditLogEntry,
  AuthMeResponse,
  ConfidentialFileItem,
  FranchiseMemberItem,
  FranchiseRole,
  PrivateScoutingNoteItem,
  SecurityCentreStatus,
  SessionItem,
} from "@/types/security";

type AuthMode = "login" | "register" | "reset";
type ActiveTab = "overview" | "sessions" | "mfa" | "vault" | "notes" | "members" | "audit";

const ROLE_OPTIONS: FranchiseRole[] = [
  "OWNER",
  "DIRECTOR_OF_CRICKET",
  "ANALYST",
  "SCOUT",
  "COACH",
];

function StatusBadge({ ok, trueLabel, falseLabel }: { ok: boolean; trueLabel: string; falseLabel: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${
        ok
          ? "bg-lime-500/15 text-lime-400 border border-lime-500/30"
          : "bg-amber-500/15 text-amber-300 border border-amber-500/30"
      }`}
    >
      {ok ? <CheckCircle2 className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
      {ok ? trueLabel : falseLabel}
    </span>
  );
}

export function SecurityCentreWorkspace() {
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [activeTab, setActiveTab] = useState<ActiveTab>("overview");
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Auth form states
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [mfaPrompted, setMfaPrompted] = useState(false);

  // Authenticated state
  const [me, setMe] = useState<AuthMeResponse | null>(null);
  const [status, setStatus] = useState<SecurityCentreStatus | null>(null);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [files, setFiles] = useState<ConfidentialFileItem[]>([]);
  const [notes, setNotes] = useState<PrivateScoutingNoteItem[]>([]);
  const [members, setMembers] = useState<FranchiseMemberItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);

  // MFA enrollment state
  const [mfaSecret, setMfaSecret] = useState<string | null>(null);
  const [mfaUri, setMfaUri] = useState<string | null>(null);
  const [mfaVerifyInput, setMfaVerifyInput] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);

  // Vault upload & note & member states
  const [uploadCategory, setUploadCategory] = useState("DOCUMENT");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [noteTitle, setNoteTitle] = useState("");
  const [noteContent, setNoteContent] = useState("");
  const [noteType, setNoteType] = useState<"SCOUTING_REPORT" | "INTERNAL_NOTE" | "PRIVATE_VALUATION">("SCOUTING_REPORT");
  const [noteIsFinancial, setNoteIsFinancial] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<FranchiseRole>("SCOUT");
  const [aiCheckResult, setAiCheckResult] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    setError(null);
    try {
      const [meData, statusData, sessionRows] = await Promise.all([
        fetchMe(),
        fetchSecurityStatus(),
        fetchSessions(),
      ]);
      setMe(meData);
      setStatus(statusData);
      setSessions(sessionRows);

      const orgId = meData.active_organization_id;
      if (orgId) {
        const perms = new Set(meData.permissions);
        const tasks: Promise<void>[] = [];
        if (perms.has("files:read")) {
          tasks.push(
            fetchConfidentialFiles(orgId).then(setFiles).catch(() => setFiles([]))
          );
        } else {
          setFiles([]);
        }
        if (perms.has("notes:read")) {
          tasks.push(
            fetchPrivateNotes(orgId).then(setNotes).catch(() => setNotes([]))
          );
        } else {
          setNotes([]);
        }
        if (perms.has("members:manage")) {
          tasks.push(
            fetchMembers(orgId).then(setMembers).catch(() => setMembers([]))
          );
        } else {
          setMembers([]);
        }
        if (perms.has("audit:read")) {
          tasks.push(
            fetchAuditLogs(orgId).then(setAuditLogs).catch(() => setAuditLogs([]))
          );
        } else {
          setAuditLogs([]);
        }
        await Promise.all(tasks);
      }
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 401) {
        setMe(null);
        setStatus(null);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load security workspace.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (hasStoredAuthSession()) {
      void loadWorkspace();
    } else {
      setLoading(false);
    }
  }, [loadWorkspace]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await loginAccount({
        email,
        password,
        totp_code: totpCode.trim() || undefined,
      });
      setMfaPrompted(false);
      setPassword("");
      setTotpCode("");
      await loadWorkspace();
    } catch (err) {
      if (err instanceof ApiClientError && err.code === "MFA_REQUIRED") {
        setMfaPrompted(true);
        setNotice("MFA is enabled on this account. Enter your 6-digit TOTP or recovery code.");
      } else {
        setError(err instanceof Error ? err.message : "Sign in failed.");
      }
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await registerAccount({
        email,
        full_name: fullName,
        password,
        organization_name: orgName.trim() || undefined,
      });
      setPassword("");
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    }
  };

  const handleResetRequest = async () => {
    setError(null);
    setNotice(null);
    try {
      const res = await requestPasswordReset(email);
      setNotice(
        res.dev_reset_token
          ? `${res.message} Development token (SMTP unconfigured): ${res.dev_reset_token}`
          : res.message
      );
      if (res.dev_reset_token) {
        setResetToken(res.dev_reset_token);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Password reset request failed.");
    }
  };

  const handleResetConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await confirmPasswordReset({ token: resetToken, new_password: newPassword });
      setNotice(`Password reset complete. Revoked ${res.sessions_revoked} active session(s).`);
      setResetToken("");
      setNewPassword("");
      setAuthMode("login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Password reset confirmation failed.");
    }
  };

  const handleLogout = async () => {
    await logoutAccount();
    setMe(null);
    setStatus(null);
    setSessions([]);
    setNotice("Signed out and session revoked.");
  };

  const handleRevokeSession = async (sessionId: string) => {
    setError(null);
    try {
      await revokeSession(sessionId);
      setNotice("Session revoked immediately.");
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke session.");
    }
  };

  const handleSwitchOrg = async (orgId: string) => {
    setError(null);
    try {
      await switchOrganization(orgId);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to switch workspace.");
    }
  };

  const handleMfaSetup = async () => {
    setError(null);
    try {
      const res = await setupMfa();
      setMfaSecret(res.secret);
      setMfaUri(res.otpauth_uri);
      setRecoveryCodes([]);
      setNotice("Authenticator secret generated. Verify a 6-digit code to activate MFA.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "MFA setup failed.");
    }
  };

  const handleMfaEnable = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await enableMfa(mfaVerifyInput);
      setRecoveryCodes(res.recovery_codes);
      setMfaSecret(null);
      setMfaUri(null);
      setMfaVerifyInput("");
      setNotice("TOTP MFA enabled. Save recovery codes offline immediately.");
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "MFA verification failed.");
    }
  };

  const handleMfaDisable = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await disableMfa(mfaVerifyInput);
      setMfaVerifyInput("");
      setNotice("MFA disabled.");
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not disable MFA.");
    }
  };

  const handleUploadVault = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!me?.active_organization_id || !uploadFile) return;
    setError(null);
    try {
      const res = await uploadConfidentialFile(me.active_organization_id, uploadCategory, uploadFile);
      setNotice(`Uploaded '${res.original_filename}' (scan=${res.scan_status}, SHA-256 prefix ${res.sha256_hash.slice(0, 12)}).`);
      setUploadFile(null);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "File upload rejected.");
    }
  };

  const handleSignedDownload = async (fileId: string) => {
    if (!me?.active_organization_id) return;
    setError(null);
    try {
      const res = await createSignedFileDownloadUrl(me.active_organization_id, fileId);
      setNotice(`Issued ${res.expires_in_seconds}s signed download URL.`);
      window.open(res.download_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Signed download denied.");
    }
  };

  const handleDeleteVaultFile = async (fileId: string) => {
    if (!me?.active_organization_id) return;
    setError(null);
    try {
      await deleteConfidentialFile(me.active_organization_id, fileId);
      setNotice("File deleted from private vault.");
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "File deletion denied.");
    }
  };

  const handleCreateNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!me?.active_organization_id) return;
    setError(null);
    try {
      await createPrivateNote(me.active_organization_id, {
        note_type: noteType,
        title: noteTitle,
        content: noteContent,
        is_financial: noteIsFinancial || noteType === "PRIVATE_VALUATION",
      });
      setNoteTitle("");
      setNoteContent("");
      setNoteIsFinancial(false);
      setNotice("Private note saved.");
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save note.");
    }
  };

  const handleInviteMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!me?.active_organization_id) return;
    setError(null);
    try {
      await inviteMember(me.active_organization_id, inviteEmail, inviteRole);
      setInviteEmail("");
      setNotice("Member RBAC role assigned.");
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not assign member.");
    }
  };

  const handleRoleUpdate = async (membershipId: string, role: FranchiseRole) => {
    if (!me?.active_organization_id) return;
    setError(null);
    try {
      await updateMemberRole(me.active_organization_id, membershipId, role);
      setNotice("Member role updated.");
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Role update denied.");
    }
  };

  const handleExportCsv = async () => {
    if (!me?.active_organization_id) return;
    setError(null);
    try {
      const raw = typeof window !== "undefined" ? window.sessionStorage.getItem(AUTH_STORAGE_KEY) : null;
      const parsed = raw ? (JSON.parse(raw) as { access_token?: string }) : {};
      const resp = await fetch(
        `${API_BASE_URL}/api/v1/security/exports/shortlist.csv?organization_id=${encodeURIComponent(
          me.active_organization_id
        )}`,
        {
          credentials: "include",
          headers: parsed.access_token ? { Authorization: `Bearer ${parsed.access_token}` } : {},
        }
      );
      if (!resp.ok) {
        throw new Error(`Export blocked (HTTP ${resp.status}). Owner or Director role required.`);
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "franchise_shortlist.csv";
      a.click();
      URL.revokeObjectURL(url);
      setNotice("Shortlist CSV exported safely (formula-injection neutralized).");
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV export failed.");
    }
  };

  const handleAiGuardrailCheck = async () => {
    if (!me?.active_organization_id) return;
    setError(null);
    try {
      const res = await runAiConfidentialityCheck(me.active_organization_id);
      setAiCheckResult(
        res.external_ai_allowed
          ? `ALLOWED (${res.policy})`
          : `BLOCKED (${res.policy}): ${res.reason ?? "External AI sharing disabled."}`
      );
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Guardrail check failed.");
    }
  };

  if (loading) {
    return (
      <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-sm text-[var(--text-secondary)]">
        Loading Security &amp; Privacy Centre...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
            Phase 8 — Auth, Multi-Tenant RLS, RBAC &amp; Confidential Vault
          </span>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Security &amp; Privacy Centre
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Honest live configuration status, session revocation, TOTP MFA, private franchise vault, RBAC governance, and append-only audit logs.
          </p>
        </div>

        {me && (
          <div className="flex flex-wrap items-center gap-2">
            {me.organizations.length > 0 && (
              <select
                aria-label="Active franchise workspace"
                value={me.active_organization_id ?? ""}
                onChange={(e) => void handleSwitchOrg(e.target.value)}
                className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
              >
                {me.organizations.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name} ({o.role})
                  </option>
                ))}
              </select>
            )}
            <span className="rounded border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-xs font-medium text-[var(--accent-cyan)]">
              {me.role ?? "NO ORG"}
            </span>
            <button
              type="button"
              onClick={() => void handleLogout()}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </button>
          </div>
        )}
      </div>

      {notice && (
        <div className="rounded-md border border-lime-500/30 bg-lime-500/10 px-4 py-2.5 text-sm text-lime-200">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-2.5 text-sm text-red-200">
          {error}
        </div>
      )}

      {!me ? (
        <section className="mx-auto max-w-lg rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6">
          <div className="mb-5 flex gap-2 border-b border-[var(--border-subtle)] pb-3">
            {(["login", "register", "reset"] as AuthMode[]).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => {
                  setAuthMode(m);
                  setError(null);
                  setNotice(null);
                }}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold uppercase tracking-wide ${
                  authMode === m
                    ? "bg-cyan-500/20 text-[var(--accent-cyan)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {m === "login" ? "Sign In" : m === "register" ? "Register" : "Password Reset"}
              </button>
            ))}
          </div>

          {authMode === "login" && (
            <form onSubmit={(e) => void handleLogin(e)} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)]">Email</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm text-[var(--text-primary)]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)]">Password</label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm text-[var(--text-primary)]"
                />
              </div>
              {mfaPrompted && (
                <div>
                  <label className="block text-xs font-medium text-[var(--accent-cyan)]">
                    MFA TOTP / Recovery Code
                  </label>
                  <input
                    type="text"
                    value={totpCode}
                    onChange={(e) => setTotpCode(e.target.value)}
                    placeholder="123456"
                    className="mt-1 w-full rounded-md border border-cyan-500/40 bg-[var(--bg-canvas)] px-3 py-2 font-mono text-sm text-[var(--text-primary)]"
                  />
                </div>
              )}
              <button
                type="submit"
                className="w-full rounded-md bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
              >
                Sign In Securely
              </button>
            </form>
          )}

          {authMode === "register" && (
            <form onSubmit={(e) => void handleRegister(e)} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)]">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm text-[var(--text-primary)]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)]">Email</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm text-[var(--text-primary)]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)]">
                  Password (min 12 chars)
                </label>
                <input
                  type="password"
                  required
                  minLength={12}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm text-[var(--text-primary)]"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--text-secondary)]">
                  Franchise Workspace Name (optional — creates Owner tenant)
                </label>
                <input
                  type="text"
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm text-[var(--text-primary)]"
                />
              </div>
              <button
                type="submit"
                className="w-full rounded-md bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
              >
                Create Account
              </button>
            </form>
          )}

          {authMode === "reset" && (
            <div className="space-y-5">
              <div className="space-y-2">
                <label className="block text-xs font-medium text-[var(--text-secondary)]">Account Email</label>
                <div className="flex gap-2">
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="flex-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm text-[var(--text-primary)]"
                  />
                  <button
                    type="button"
                    onClick={() => void handleResetRequest()}
                    className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 text-xs font-semibold text-[var(--text-primary)]"
                  >
                    Request Token
                  </button>
                </div>
              </div>
              <form onSubmit={(e) => void handleResetConfirm(e)} className="space-y-3 border-t border-[var(--border-subtle)] pt-4">
                <div>
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">Reset Token</label>
                  <input
                    type="text"
                    required
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 font-mono text-xs text-[var(--text-primary)]"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[var(--text-secondary)]">New Password (min 12 chars)</label>
                  <input
                    type="password"
                    required
                    minLength={12}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-sm text-[var(--text-primary)]"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full rounded-md bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
                >
                  Confirm Reset &amp; Revoke Sessions
                </button>
              </form>
            </div>
          )}

          <p className="mt-5 text-xs text-[var(--text-muted)]">
            Private franchise budgets, shortlists, scouting notes, confidential files, and audit logs require authentication and tenant RBAC authorization.
          </p>
        </section>
      ) : (
        <div className="space-y-6">
          {/* Tabs */}
          <div className="flex flex-wrap gap-2 border-b border-[var(--border-subtle)] pb-2" role="tablist">
            {(
              [
                ["overview", "Posture & Alerts"],
                ["sessions", "Active Sessions"],
                ["mfa", "MFA (TOTP)"],
                ["vault", "Confidential Vault"],
                ["notes", "Private Notes"],
                ["members", "Team RBAC"],
                ["audit", "Audit Log"],
              ] as Array<[ActiveTab, string]>
            ).map(([id, label]) => (
              <button
                key={id}
                role="tab"
                aria-selected={activeTab === id}
                type="button"
                onClick={() => setActiveTab(id)}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold transition-colors ${
                  activeTab === id
                    ? "bg-cyan-500/20 text-[var(--accent-cyan)]"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface)] hover:text-[var(--text-primary)]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {activeTab === "overview" && status && (
            <div className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                  <div className="text-xs text-[var(--text-muted)]">Signed-in Identity</div>
                  <div className="mt-1 truncate text-sm font-semibold text-[var(--text-primary)]">{me.email}</div>
                  <div className="mt-2">
                    <StatusBadge ok={status.mfa_enabled} trueLabel="MFA Enabled" falseLabel="MFA Off" />
                  </div>
                </div>
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                  <div className="text-xs text-[var(--text-muted)]">Active Sessions</div>
                  <div className="mt-1 text-2xl font-semibold text-[var(--text-primary)]">
                    {status.active_sessions_count}
                  </div>
                </div>
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                  <div className="text-xs text-[var(--text-muted)]">Failed Logins (24h)</div>
                  <div className="mt-1 text-2xl font-semibold text-[var(--text-primary)]">
                    {status.failed_logins_24h}
                  </div>
                </div>
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                  <div className="text-xs text-[var(--text-muted)]">Environment</div>
                  <div className="mt-1 font-mono text-sm font-semibold text-[var(--text-primary)]">
                    {status.configuration.environment}
                  </div>
                </div>
              </div>

              <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
                    <ShieldCheck className="h-4 w-4 text-[var(--accent-cyan)]" />
                    <span>Honest Live Configuration Posture</span>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => void handleAiGuardrailCheck()}
                      className="rounded-md border border-[var(--border-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    >
                      Test AI Confidentiality Policy
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleExportCsv()}
                      className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Export Shortlist CSV
                    </button>
                  </div>
                </div>
                {aiCheckResult && (
                  <p className="mt-2 rounded bg-[var(--bg-canvas)] px-3 py-1.5 font-mono text-xs text-amber-300">
                    {aiCheckResult}
                  </p>
                )}

                <div className="mt-4 grid gap-3 md:grid-cols-2">
                  <div className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2.5 text-xs">
                    <span>TLS / HTTPS Transport</span>
                    <StatusBadge ok={status.configuration.tls_enabled} trueLabel="ENABLED" falseLabel="NOT CONFIGURED" />
                  </div>
                  <div className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2.5 text-xs">
                    <span>Vault Encryption at Rest</span>
                    <StatusBadge
                      ok={status.configuration.encryption_at_rest_enabled}
                      trueLabel="ENABLED"
                      falseLabel="NOT CONFIGURED"
                    />
                  </div>
                  <div className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2.5 text-xs">
                    <span>PostgreSQL RLS Policies</span>
                    <StatusBadge
                      ok={status.configuration.rls_policies_configured}
                      trueLabel="CONFIGURED"
                      falseLabel="OFF"
                    />
                  </div>
                  <div className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2.5 text-xs">
                    <span>External AI Sharing</span>
                    <StatusBadge
                      ok={!status.configuration.external_ai_sharing_allowed}
                      trueLabel="BLOCKED (SAFE)"
                      falseLabel="ENABLED"
                    />
                  </div>
                  <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2.5 text-xs text-[var(--text-secondary)]">
                    <span className="font-semibold text-[var(--text-primary)]">Backup Status: </span>
                    {status.configuration.backup_status}
                  </div>
                  <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2.5 text-xs text-[var(--text-secondary)]">
                    <span className="font-semibold text-[var(--text-primary)]">OWASP ZAP: </span>
                    {status.configuration.owasp_zap_status}
                  </div>
                </div>
              </section>

              <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
                <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
                  <ShieldAlert className="h-4 w-4 text-amber-400" />
                  <span>Recent Security Alerts (24h)</span>
                </div>
                {status.recent_alerts.length === 0 ? (
                  <p className="mt-3 text-xs text-[var(--text-muted)]">No WARN/HIGH/CRITICAL alerts recorded in the last 24 hours.</p>
                ) : (
                  <ul className="mt-3 space-y-2 text-xs">
                    {status.recent_alerts.map((a) => (
                      <li key={a.id} className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-amber-300">{a.event_type} ({a.severity})</span>
                          <span className="text-[var(--text-muted)]">{new Date(a.created_at).toLocaleString()}</span>
                        </div>
                        <p className="mt-1 text-[var(--text-secondary)]">{a.message}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          )}

          {activeTab === "sessions" && (
            <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">User Sessions &amp; Revocation</h2>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                    <tr>
                      <th className="py-2 pr-4">Created</th>
                      <th className="py-2 pr-4">IP</th>
                      <th className="py-2 pr-4">MFA</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {sessions.map((s) => (
                      <tr key={s.id}>
                        <td className="py-2 pr-4">{new Date(s.created_at).toLocaleString()}</td>
                        <td className="py-2 pr-4 font-mono">{s.ip_address ?? "unknown"}</td>
                        <td className="py-2 pr-4">{s.mfa_verified ? "Verified" : "No"}</td>
                        <td className="py-2 pr-4">{s.revoked_at ? "Revoked" : "Active"}</td>
                        <td className="py-2">
                          {!s.revoked_at && (
                            <button
                              type="button"
                              onClick={() => void handleRevokeSession(s.id)}
                              className="rounded border border-red-500/40 px-2 py-1 text-[11px] text-red-300 hover:bg-red-500/10"
                            >
                              Revoke
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {activeTab === "mfa" && (
            <section className="max-w-xl rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 space-y-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
                <KeyRound className="h-4 w-4 text-[var(--accent-cyan)]" />
                <span>TOTP Multi-Factor Authentication (RFC 6238)</span>
              </div>
              <StatusBadge ok={me.mfa_enabled} trueLabel="MFA ACTIVE" falseLabel="MFA NOT ENABLED" />

              {!me.mfa_enabled ? (
                <div className="space-y-4">
                  <button
                    type="button"
                    onClick={() => void handleMfaSetup()}
                    className="rounded-md bg-cyan-500 px-3 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
                  >
                    Generate TOTP Secret
                  </button>
                  {mfaSecret && (
                    <form onSubmit={(e) => void handleMfaEnable(e)} className="space-y-3 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4">
                      <p className="text-xs text-[var(--text-secondary)]">Secret (enter manually in authenticator app):</p>
                      <code className="block break-all rounded bg-slate-900 p-2 text-xs text-cyan-300">{mfaSecret}</code>
                      {mfaUri && <p className="break-all font-mono text-[10px] text-[var(--text-muted)]">{mfaUri}</p>}
                      <input
                        type="text"
                        required
                        placeholder="6-digit code"
                        value={mfaVerifyInput}
                        onChange={(e) => setMfaVerifyInput(e.target.value)}
                        className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 font-mono text-sm"
                      />
                      <button type="submit" className="rounded bg-lime-400 px-3 py-1.5 text-xs font-semibold text-slate-950">
                        Verify &amp; Enable MFA
                      </button>
                    </form>
                  )}
                </div>
              ) : (
                <form onSubmit={(e) => void handleMfaDisable(e)} className="space-y-3">
                  <p className="text-xs text-[var(--text-secondary)]">Enter current 6-digit TOTP code to disable MFA:</p>
                  <input
                    type="text"
                    required
                    value={mfaVerifyInput}
                    onChange={(e) => setMfaVerifyInput(e.target.value)}
                    className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-1.5 font-mono text-sm"
                  />
                  <button type="submit" className="rounded border border-red-500/40 px-3 py-1.5 text-xs font-semibold text-red-300">
                    Disable MFA
                  </button>
                </form>
              )}

              {recoveryCodes.length > 0 && (
                <div className="rounded border border-amber-500/40 bg-amber-500/10 p-3">
                  <p className="text-xs font-semibold text-amber-200">One-Time Recovery Codes (shown once):</p>
                  <div className="mt-2 grid grid-cols-2 gap-1 font-mono text-xs text-amber-100">
                    {recoveryCodes.map((c) => (
                      <span key={c}>{c}</span>
                    ))}
                  </div>
                </div>
              )}
            </section>
          )}

          {activeTab === "vault" && (
            <section className="space-y-4 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
                <FileLock2 className="h-4 w-4 text-[var(--accent-cyan)]" />
                <span>Private Confidential File Vault</span>
              </div>
              {me.permissions.includes("files:write") && (
                <form onSubmit={(e) => void handleUploadVault(e)} className="flex flex-wrap items-center gap-2">
                  <select
                    value={uploadCategory}
                    onChange={(e) => setUploadCategory(e.target.value)}
                    className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1.5 text-xs"
                  >
                    <option value="DOCUMENT">DOCUMENT</option>
                    <option value="SCOUTING_REPORT">SCOUTING_REPORT</option>
                    <option value="AUCTION_LIST">AUCTION_LIST (Financial)</option>
                    <option value="BUDGET_SHEET">BUDGET_SHEET (Financial)</option>
                    <option value="VALUATION_FILE">VALUATION_FILE (Financial)</option>
                  </select>
                  <input
                    type="file"
                    onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                    className="text-xs"
                  />
                  <button
                    type="submit"
                    disabled={!uploadFile}
                    className="inline-flex items-center gap-1 rounded bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 disabled:opacity-40"
                  >
                    <Upload className="h-3.5 w-3.5" />
                    Upload to Vault
                  </button>
                </form>
              )}
              {files.length === 0 ? (
                <p className="text-xs text-[var(--text-muted)]">No accessible confidential files for your role.</p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {files.map((f) => (
                    <li key={f.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2">
                      <div>
                        <span className="font-semibold text-[var(--text-primary)]">{f.original_filename}</span>
                        <span className="ml-2 font-mono text-[var(--text-muted)]">
                          {f.file_category} · {f.scan_status} · {f.is_encrypted_at_rest ? "Encrypted" : "Unencrypted (KMS off)"}
                        </span>
                      </div>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => void handleSignedDownload(f.id)}
                          className="rounded border border-cyan-500/40 px-2 py-1 text-cyan-300"
                        >
                          Signed Download
                        </button>
                        {me.permissions.includes("files:delete") && (
                          <button
                            type="button"
                            onClick={() => void handleDeleteVaultFile(f.id)}
                            className="inline-flex items-center gap-1 rounded border border-red-500/40 px-2 py-1 text-red-300"
                          >
                            <Trash2 className="h-3 w-3" />
                            Delete
                          </button>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}

          {activeTab === "notes" && (
            <section className="space-y-4 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">Private Scouting &amp; Valuation Notes</h2>
              {me.permissions.includes("notes:write") && (
                <form onSubmit={(e) => void handleCreateNote(e)} className="space-y-2">
                  <div className="flex flex-wrap gap-2">
                    <input
                      type="text"
                      required
                      placeholder="Note title"
                      value={noteTitle}
                      onChange={(e) => setNoteTitle(e.target.value)}
                      className="flex-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-1.5 text-xs"
                    />
                    <select
                      value={noteType}
                      onChange={(e) => setNoteType(e.target.value as typeof noteType)}
                      className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1.5 text-xs"
                    >
                      <option value="SCOUTING_REPORT">Scouting Report</option>
                      <option value="INTERNAL_NOTE">Internal Note</option>
                      <option value="PRIVATE_VALUATION">Private Valuation (Financial)</option>
                    </select>
                  </div>
                  <textarea
                    required
                    rows={3}
                    placeholder="Evidence-backed private note..."
                    value={noteContent}
                    onChange={(e) => setNoteContent(e.target.value)}
                    className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-xs"
                  />
                  <div className="flex items-center justify-between">
                    <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                      <input
                        type="checkbox"
                        checked={noteIsFinancial}
                        onChange={(e) => setNoteIsFinancial(e.target.checked)}
                      />
                      Mark as financial (hidden from Scout/Coach)
                    </label>
                    <button type="submit" className="rounded bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950">
                      Save Note
                    </button>
                  </div>
                </form>
              )}
              <ul className="space-y-2 text-xs">
                {notes.map((n) => (
                  <li key={n.id} className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--text-primary)]">{n.title}</span>
                      <span className="font-mono text-[var(--text-muted)]">
                        {n.note_type} {n.is_financial ? "· FINANCIAL" : ""}
                      </span>
                    </div>
                    <p className="mt-1 whitespace-pre-wrap text-[var(--text-secondary)]">{n.content}</p>
                  </li>
                ))}
                {notes.length === 0 && <li className="text-[var(--text-muted)]">No notes visible for your role.</li>}
              </ul>
            </section>
          )}

          {activeTab === "members" && (
            <section className="space-y-4 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
                <Users className="h-4 w-4 text-[var(--accent-cyan)]" />
                <span>Franchise RBAC Management (Owner Only)</span>
              </div>
              {!me.permissions.includes("members:manage") ? (
                <p className="text-xs text-[var(--text-muted)]">Only the franchise OWNER can manage member roles.</p>
              ) : (
                <>
                  <form onSubmit={(e) => void handleInviteMember(e)} className="flex flex-wrap gap-2">
                    <input
                      type="email"
                      required
                      placeholder="Registered user email"
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      className="flex-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-1.5 text-xs"
                    />
                    <select
                      value={inviteRole}
                      onChange={(e) => setInviteRole(e.target.value as FranchiseRole)}
                      className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1.5 text-xs"
                    >
                      {ROLE_OPTIONS.map((r) => (
                        <option key={r} value={r}>{r}</option>
                      ))}
                    </select>
                    <button type="submit" className="rounded bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950">
                      Assign Role
                    </button>
                  </form>
                  <ul className="space-y-2 text-xs">
                    {members.map((m) => (
                      <li key={m.membership_id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2">
                        <span>
                          <strong className="text-[var(--text-primary)]">{m.full_name}</strong>{" "}
                          <span className="text-[var(--text-muted)]">({m.email})</span>
                        </span>
                        <select
                          aria-label={`Role for ${m.email}`}
                          value={m.role}
                          onChange={(e) => void handleRoleUpdate(m.membership_id, e.target.value as FranchiseRole)}
                          className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-xs"
                        >
                          {ROLE_OPTIONS.map((r) => (
                            <option key={r} value={r}>{r}</option>
                          ))}
                        </select>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </section>
          )}

          {activeTab === "audit" && (
            <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">Append-Only Security Audit Log</h2>
              {!me.permissions.includes("audit:read") ? (
                <p className="mt-2 text-xs text-[var(--text-muted)]">Requires OWNER or DIRECTOR_OF_CRICKET role.</p>
              ) : (
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                      <tr>
                        <th className="py-2 pr-3">Timestamp</th>
                        <th className="py-2 pr-3">Event</th>
                        <th className="py-2 pr-3">Severity</th>
                        <th className="py-2">Message</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-subtle)]">
                      {auditLogs.map((a) => (
                        <tr key={a.id}>
                          <td className="py-2 pr-3 whitespace-nowrap">{new Date(a.created_at).toLocaleString()}</td>
                          <td className="py-2 pr-3 font-mono">{a.event_type}</td>
                          <td className="py-2 pr-3 font-mono">{a.severity}</td>
                          <td className="py-2 text-[var(--text-secondary)]">{a.message}</td>
                        </tr>
                      ))}
                      {auditLogs.length === 0 && (
                        <tr>
                          <td colSpan={4} className="py-4 text-[var(--text-muted)]">No audit logs recorded yet.</td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
        </div>
      )}
    </div>
  );
}
