"""Phase 8 unit & contract tests for Auth, TOTP MFA, RBAC, Vault scanning, RLS migration & OpenAPI."""

import subprocess
import sys
import time
from pathlib import Path

import pytest

from app.core.logging import redact_dict, redact_sensitive_text
from app.core.rbac import FranchiseRole, can_view_financial_data, has_permission
from app.core.security import (
    InMemoryRateLimiter,
    _totp_at_counter,
    build_totp_uri,
    generate_opaque_token,
    generate_recovery_codes,
    generate_totp_secret,
    hash_password,
    hash_token_sha256,
    sanitize_csv_cell,
    scan_uploaded_file,
    sign_file_download_token,
    verify_file_download_token,
    verify_password,
    verify_totp_code,
)
from app.database.base import Base
import app.models  # noqa: F401


def test_argon2_password_policy_and_totp_rfc6238() -> None:
    pw = "Strong!Franchise#Pass2026"
    hashed = hash_password(pw)
    assert hashed.startswith("$argon2id$")
    assert verify_password(pw, hashed) is True
    assert verify_password("WrongPassword123!", hashed) is False
    with pytest.raises(ValueError):
        hash_password("short")

    secret = generate_totp_secret()
    assert len(secret) >= 16
    now_step = int(time.time()) // 30
    valid_code = _totp_at_counter(secret, now_step)
    assert verify_totp_code(secret, valid_code) is True
    assert verify_totp_code(secret, "000000" if valid_code != "000000" else "999999") is False
    assert verify_totp_code(secret, "abcdef") is False
    uri = build_totp_uri(secret, "owner@franchise.test")
    assert uri.startswith("otpauth://totp/") and secret in uri

    plain_codes, hashed_codes = generate_recovery_codes(6)
    assert len(plain_codes) == 6 and len(hashed_codes) == 6
    assert hash_token_sha256(plain_codes[0]) == hashed_codes[0]
    assert generate_opaque_token(24) != generate_opaque_token(24)


def test_signed_download_token_expiry_and_tampering() -> None:
    secret = "unit-test-hmac-secret-value-123456"
    valid_exp = int(time.time()) + 60
    tok = sign_file_download_token("file-123", "org-456", valid_exp, secret)
    assert verify_file_download_token(tok, secret) == ("file-123", "org-456")
    # Tampered signature or wrong org/file rejected
    assert verify_file_download_token(tok + "a", secret) is None
    assert verify_file_download_token(tok.replace("org-456", "org-999"), secret) is None
    assert verify_file_download_token(tok, "different-secret") is None
    # Expired token rejected
    expired_tok = sign_file_download_token("file-123", "org-456", int(time.time()) - 5, secret)
    assert verify_file_download_token(expired_tok, secret) is None


def test_csv_formula_neutralization_and_malware_heuristic_scan() -> None:
    assert sanitize_csv_cell("=CMD|' /C calc'!A0").startswith("'")
    assert sanitize_csv_cell("+1+1").startswith("'")
    assert sanitize_csv_cell("-100").startswith("'")
    assert sanitize_csv_cell("@SUM(A1:A2)").startswith("'")
    assert sanitize_csv_cell("Normal Player") == "Normal Player"

    assert scan_uploaded_file("../evil.csv", b"a,b")[0] == "QUARANTINED"
    assert scan_uploaded_file("payload.exe", b"hello")[0] == "QUARANTINED"
    assert scan_uploaded_file("notes.pdf", b"MZ\x90\x00fake-pe")[0] == "QUARANTINED"
    assert scan_uploaded_file("list.csv", b"name\n<script>alert(1)</script>")[0] == "QUARANTINED"
    assert scan_uploaded_file("notes.txt", b"Clean scouting observation.")[0] == "CLEAN_HEURISTIC"


def test_rate_limiter_and_log_secret_redaction() -> None:
    limiter = InMemoryRateLimiter()
    assert limiter.check("login:test", max_requests=2, window_seconds=60) is True
    assert limiter.check("login:test", max_requests=2, window_seconds=60) is True
    assert limiter.check("login:test", max_requests=2, window_seconds=60) is False

    redacted = redact_sensitive_text("password=SuperSecret123 token=abc.def bearer=xyz")
    assert "SuperSecret123" not in redacted
    assert "abc.def" not in redacted
    assert "xyz" not in redacted
    assert "[REDACTED]" in redacted

    d = redact_dict(
        {
            "email": "user@test.com",
            "password_hash": "$argon2id$secret",
            "nested": {"csrf_token": "raw-csrf", "note": "api_key=k12345"},
        }
    )
    assert d["email"] == "user@test.com"
    assert d["password_hash"] == "[REDACTED]"
    assert d["nested"]["csrf_token"] == "[REDACTED]"
    assert "k12345" not in d["nested"]["note"]


def test_five_role_rbac_matrix_blocks_financial_access_for_scout_and_coach() -> None:
    assert has_permission(FranchiseRole.OWNER.value, "members:manage") is True
    assert has_permission(FranchiseRole.OWNER.value, "export:financial") is True
    assert has_permission(FranchiseRole.DIRECTOR_OF_CRICKET.value, "budget:write") is True
    assert has_permission(FranchiseRole.DIRECTOR_OF_CRICKET.value, "members:manage") is False

    # Analyst has restricted budget only -> full budget:read and financial CSV export MUST be False
    assert has_permission(FranchiseRole.ANALYST.value, "budget:read") is False
    assert has_permission(FranchiseRole.ANALYST.value, "export:financial") is False
    assert can_view_financial_data(FranchiseRole.ANALYST.value) is True

    # Scout & Coach MUST NOT view budgets, valuations, financial files/notes, or financial exports
    for role in (FranchiseRole.SCOUT.value, FranchiseRole.COACH.value):
        assert can_view_financial_data(role) is False
        assert has_permission(role, "budget:read") is False
        assert has_permission(role, "files:read_financial") is False
        assert has_permission(role, "export:financial") is False
        assert has_permission(role, "audit:read") is False

    assert has_permission(FranchiseRole.COACH.value, "shortlist:read") is False
    assert has_permission(FranchiseRole.SCOUT.value, "shortlist:read") is True


def test_phase8_tables_and_rls_migration_offline_sql() -> None:
    expected = {
        "user_sessions",
        "password_reset_tokens",
        "confidential_files",
        "private_scouting_notes",
        "security_audit_logs",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))

    backend_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=str(backend_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    for tbl in (
        "user_sessions",
        "password_reset_tokens",
        "confidential_files",
        "private_scouting_notes",
        "security_audit_logs",
    ):
        assert f"CREATE TABLE {tbl}" in result.stdout
    assert "ENABLE ROW LEVEL SECURITY" in result.stdout
    assert "CREATE POLICY confidential_files_tenant_isolation" in result.stdout
    assert "CREATE POLICY private_scouting_notes_tenant_isolation" in result.stdout


@pytest.mark.asyncio
async def test_phase8_auth_security_routes_and_headers(async_client) -> None:
    res = await async_client.get("/openapi.json")
    assert res.status_code == 200
    paths = res.json()["paths"]
    for route in (
        "/api/v1/auth/register",
        "/api/v1/auth/login",
        "/api/v1/auth/logout",
        "/api/v1/auth/me",
        "/api/v1/auth/sessions",
        "/api/v1/auth/sessions/{session_id}",
        "/api/v1/auth/password-reset/request",
        "/api/v1/auth/password-reset/confirm",
        "/api/v1/auth/mfa/setup",
        "/api/v1/auth/mfa/verify-enable",
        "/api/v1/auth/mfa/disable",
        "/api/v1/security/status",
        "/api/v1/security/audit-logs",
        "/api/v1/security/members",
        "/api/v1/security/files",
        "/api/v1/security/files/{file_id}/signed-url",
        "/api/v1/security/files/download",
        "/api/v1/security/notes",
        "/api/v1/security/exports/shortlist.csv",
        "/api/v1/security/ai/confidentiality-check",
    ):
        assert route in paths, f"Missing route {route}"

    # Verify unauthenticated requests are blocked with 401 and defensive headers are set
    blocked = await async_client.get("/api/v1/security/status")
    assert blocked.status_code == 401
    assert blocked.headers.get("X-Content-Type-Options") == "nosniff"
    assert blocked.headers.get("X-Frame-Options") == "DENY"
    assert blocked.headers.get("X-XSS-Protection") == "0"
    assert blocked.headers.get("Cache-Control") == "no-store"

    # Also verify private auction endpoints refuse unauthenticated access
    auction_blocked = await async_client.get("/api/v1/auction/dashboard")
    assert auction_blocked.status_code == 401
