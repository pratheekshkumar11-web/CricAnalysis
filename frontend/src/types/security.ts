export type FranchiseRole =
  | "OWNER"
  | "DIRECTOR_OF_CRICKET"
  | "ANALYST"
  | "SCOUT"
  | "COACH";

export interface AuthSessionResponse {
  access_token: string;
  token_type: string;
  csrf_token: string;
  expires_at: string;
  user_id: string;
  email: string;
  full_name: string;
  mfa_enabled: boolean;
  active_organization_id: string | null;
  role: FranchiseRole | null;
  permissions: string[];
}

export interface AuthMeResponse {
  user_id: string;
  email: string;
  full_name: string;
  mfa_enabled: boolean;
  active_organization_id: string | null;
  role: FranchiseRole | null;
  permissions: string[];
  organizations: Array<{
    id: string;
    name: string;
    role: FranchiseRole;
  }>;
}

export interface SessionItem {
  id: string;
  active_organization_id: string | null;
  ip_address: string | null;
  user_agent: string | null;
  expires_at: string;
  revoked_at: string | null;
  mfa_verified: boolean;
  created_at: string;
}

export interface SecurityConfigurationPosture {
  environment: string;
  tls_enabled: boolean;
  encryption_at_rest_enabled: boolean;
  rls_policies_configured: boolean;
  external_ai_sharing_allowed: boolean;
  backup_status: string;
  owasp_zap_status: string;
}

export interface SecurityAlertItem {
  id: string;
  event_type: string;
  severity: string;
  message: string;
  created_at: string;
}

export interface SecurityCentreStatus {
  mfa_enabled: boolean;
  active_sessions_count: number;
  failed_logins_24h: number;
  active_organization_id: string | null;
  role: FranchiseRole | null;
  configuration: SecurityConfigurationPosture;
  recent_alerts: SecurityAlertItem[];
}

export interface AuditLogEntry {
  id: string;
  organization_id: string | null;
  user_id: string | null;
  event_type: string;
  severity: string;
  ip_address: string | null;
  resource_type: string | null;
  resource_id: string | null;
  message: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface FranchiseMemberItem {
  membership_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: FranchiseRole;
  mfa_enabled: boolean;
}

export interface ConfidentialFileItem {
  id: string;
  original_filename: string;
  file_category: string;
  size_bytes: number;
  scan_status: string;
  is_encrypted_at_rest: boolean;
  created_at: string;
}

export interface PrivateScoutingNoteItem {
  id: string;
  player_id: string | null;
  note_type: "SCOUTING_REPORT" | "INTERNAL_NOTE" | "PRIVATE_VALUATION";
  title: string;
  content: string;
  is_financial: boolean;
  created_at: string;
}
