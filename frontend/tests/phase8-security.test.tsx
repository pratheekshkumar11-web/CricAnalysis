import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SecurityCentreWorkspace } from "@/components/SecurityCentreWorkspace";
import { AUTH_STORAGE_KEY } from "@/lib/api";

describe("Phase 8 Security Centre Workspace", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("renders Sign In, Register, and Password Reset views when unauthenticated", async () => {
    render(<SecurityCentreWorkspace />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Sign In Securely/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Register" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Password Reset" })).toBeInTheDocument();
    });
  });

  it("displays honest NOT CONFIGURED TLS/encryption posture, active sessions, MFA status, and alerts when authenticated", async () => {
    window.sessionStorage.setItem(
      AUTH_STORAGE_KEY,
      JSON.stringify({ access_token: "test-tok", csrf_token: "test-csrf" })
    );

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/api/v1/auth/me")) {
          return new Response(
            JSON.stringify({
              user_id: "u-1",
              email: "owner@alpha.test",
              full_name: "Alpha Owner",
              mfa_enabled: false,
              active_organization_id: "org-1",
              role: "OWNER",
              permissions: ["audit:read", "members:manage", "files:read", "notes:read"],
              organizations: [{ id: "org-1", name: "Franchise Alpha", role: "OWNER" }],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.includes("/api/v1/security/status")) {
          return new Response(
            JSON.stringify({
              mfa_enabled: false,
              active_sessions_count: 2,
              failed_logins_24h: 1,
              active_organization_id: "org-1",
              role: "OWNER",
              configuration: {
                environment: "development",
                tls_enabled: false,
                encryption_at_rest_enabled: false,
                rls_policies_configured: true,
                external_ai_sharing_allowed: false,
                backup_status: "NOT_AUTOMATED_LOCAL_DEV",
                owasp_zap_status: "SCRIPT_READY_NOT_RUN_LOCALLY (scripts/run_zap_scan.ps1)",
              },
              recent_alerts: [
                {
                  id: "al-1",
                  event_type: "CROSS_TENANT_BLOCK",
                  severity: "HIGH",
                  message: "Blocked cross-tenant access attempt.",
                  created_at: new Date().toISOString(),
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      })
    );

    render(<SecurityCentreWorkspace />);

    await waitFor(() => {
      expect(screen.getByText("owner@alpha.test")).toBeInTheDocument();
      expect(screen.getAllByText("NOT CONFIGURED").length).toBeGreaterThanOrEqual(2);
      expect(screen.getByText("CONFIGURED")).toBeInTheDocument();
      expect(screen.getByText("BLOCKED (SAFE)")).toBeInTheDocument();
      expect(screen.getByText(/CROSS_TENANT_BLOCK/i)).toBeInTheDocument();
      expect(screen.getByText(/SCRIPT_READY_NOT_RUN_LOCALLY/i)).toBeInTheDocument();
    });
  });
});
