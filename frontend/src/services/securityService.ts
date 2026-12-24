import { API_BASE_URL, AUTH_STORAGE_KEY, apiFetch, apiUpload } from "@/lib/api";
import type {
  AuditLogEntry,
  AuthMeResponse,
  AuthSessionResponse,
  ConfidentialFileItem,
  FranchiseMemberItem,
  FranchiseRole,
  PrivateScoutingNoteItem,
  SecurityCentreStatus,
  SessionItem,
} from "@/types/security";

export function saveAuthSession(session: AuthSessionResponse): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(
    AUTH_STORAGE_KEY,
    JSON.stringify({
      access_token: session.access_token,
      csrf_token: session.csrf_token,
      active_organization_id: session.active_organization_id,
    })
  );
}

export function clearAuthSession(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(AUTH_STORAGE_KEY);
}

export function hasStoredAuthSession(): boolean {
  if (typeof window === "undefined") return false;
  return Boolean(window.sessionStorage.getItem(AUTH_STORAGE_KEY));
}

export async function registerAccount(payload: {
  email: string;
  full_name: string;
  password: string;
  organization_name?: string;
}): Promise<AuthSessionResponse> {
  const res = await apiFetch<AuthSessionResponse>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  saveAuthSession(res);
  return res;
}

export async function loginAccount(payload: {
  email: string;
  password: string;
  totp_code?: string;
}): Promise<AuthSessionResponse> {
  const res = await apiFetch<AuthSessionResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  saveAuthSession(res);
  return res;
}

export async function logoutAccount(): Promise<void> {
  try {
    await apiFetch<{ logged_out: boolean }>("/api/v1/auth/logout", { method: "POST" });
  } finally {
    clearAuthSession();
  }
}

export async function fetchMe(): Promise<AuthMeResponse> {
  return apiFetch<AuthMeResponse>("/api/v1/auth/me");
}

export async function switchOrganization(
  organizationId: string
): Promise<{ active_organization_id: string; role: FranchiseRole }> {
  return apiFetch("/api/v1/auth/switch-organization", {
    method: "POST",
    body: JSON.stringify({ organization_id: organizationId }),
  });
}

export async function fetchSessions(): Promise<SessionItem[]> {
  return apiFetch<SessionItem[]>("/api/v1/auth/sessions");
}

export async function revokeSession(sessionId: string): Promise<{ revoked: boolean }> {
  return apiFetch<{ revoked: boolean }>(`/api/v1/auth/sessions/${encodeURIComponent(sessionId)}`, {
    method: "DELETE",
  });
}

export async function requestPasswordReset(email: string): Promise<{
  message: string;
  dev_reset_token?: string;
  note?: string;
}> {
  return apiFetch("/api/v1/auth/password-reset/request", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export async function confirmPasswordReset(payload: {
  token: string;
  new_password: string;
}): Promise<{ password_reset: boolean; sessions_revoked: number }> {
  return apiFetch("/api/v1/auth/password-reset/confirm", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function setupMfa(): Promise<{
  secret: string;
  otpauth_uri: string;
  note: string;
}> {
  return apiFetch("/api/v1/auth/mfa/setup", { method: "POST" });
}

export async function enableMfa(totpCode: string): Promise<{
  mfa_enabled: boolean;
  recovery_codes: string[];
  warning: string;
}> {
  return apiFetch("/api/v1/auth/mfa/verify-enable", {
    method: "POST",
    body: JSON.stringify({ totp_code: totpCode }),
  });
}

export async function disableMfa(totpCode: string): Promise<{ mfa_enabled: boolean }> {
  return apiFetch("/api/v1/auth/mfa/disable", {
    method: "POST",
    body: JSON.stringify({ totp_code: totpCode }),
  });
}

export async function fetchSecurityStatus(): Promise<SecurityCentreStatus> {
  return apiFetch<SecurityCentreStatus>("/api/v1/security/status");
}

export async function fetchAuditLogs(organizationId: string): Promise<AuditLogEntry[]> {
  return apiFetch<AuditLogEntry[]>(
    `/api/v1/security/audit-logs?organization_id=${encodeURIComponent(organizationId)}`
  );
}

export async function fetchMembers(organizationId: string): Promise<FranchiseMemberItem[]> {
  return apiFetch<FranchiseMemberItem[]>(
    `/api/v1/security/members?organization_id=${encodeURIComponent(organizationId)}`
  );
}

export async function inviteMember(
  organizationId: string,
  email: string,
  role: FranchiseRole
): Promise<{ membership_id: string; email: string; role: FranchiseRole }> {
  return apiFetch(
    `/api/v1/security/members?organization_id=${encodeURIComponent(organizationId)}`,
    {
      method: "POST",
      body: JSON.stringify({ email, role }),
    }
  );
}

export async function updateMemberRole(
  organizationId: string,
  membershipId: string,
  role: FranchiseRole
): Promise<{ membership_id: string; role: FranchiseRole }> {
  return apiFetch(
    `/api/v1/security/members/${encodeURIComponent(membershipId)}?organization_id=${encodeURIComponent(organizationId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }
  );
}

export async function fetchConfidentialFiles(
  organizationId: string
): Promise<ConfidentialFileItem[]> {
  return apiFetch<ConfidentialFileItem[]>(
    `/api/v1/security/files?organization_id=${encodeURIComponent(organizationId)}`
  );
}

export async function uploadConfidentialFile(
  organizationId: string,
  fileCategory: string,
  file: File
): Promise<ConfidentialFileItem & { sha256_hash: string }> {
  const form = new FormData();
  form.append("file_category", fileCategory);
  form.append("file", file);
  return apiUpload(
    `/api/v1/security/files?organization_id=${encodeURIComponent(organizationId)}`,
    form
  );
}

export async function createSignedFileDownloadUrl(
  organizationId: string,
  fileId: string
): Promise<{ download_url: string; expires_in_seconds: number }> {
  const res = await apiFetch<{ download_path: string; expires_in_seconds: number }>(
    `/api/v1/security/files/${encodeURIComponent(fileId)}/signed-url?organization_id=${encodeURIComponent(organizationId)}`,
    { method: "POST" }
  );
  return {
    download_url: `${API_BASE_URL}${res.download_path}`,
    expires_in_seconds: res.expires_in_seconds,
  };
}

export async function deleteConfidentialFile(
  organizationId: string,
  fileId: string
): Promise<{ deleted: boolean }> {
  return apiFetch(
    `/api/v1/security/files/${encodeURIComponent(fileId)}?organization_id=${encodeURIComponent(organizationId)}`,
    { method: "DELETE" }
  );
}

export async function fetchPrivateNotes(
  organizationId: string
): Promise<PrivateScoutingNoteItem[]> {
  return apiFetch<PrivateScoutingNoteItem[]>(
    `/api/v1/security/notes?organization_id=${encodeURIComponent(organizationId)}`
  );
}

export async function createPrivateNote(
  organizationId: string,
  payload: {
    note_type: "SCOUTING_REPORT" | "INTERNAL_NOTE" | "PRIVATE_VALUATION";
    title: string;
    content: string;
    is_financial: boolean;
  }
): Promise<{ id: string; title: string; is_financial: boolean }> {
  return apiFetch(
    `/api/v1/security/notes?organization_id=${encodeURIComponent(organizationId)}`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function runAiConfidentialityCheck(organizationId: string): Promise<{
  external_ai_allowed: boolean;
  policy: string;
  reason?: string;
}> {
  return apiFetch(
    `/api/v1/security/ai/confidentiality-check?organization_id=${encodeURIComponent(organizationId)}`,
    { method: "POST" }
  );
}
