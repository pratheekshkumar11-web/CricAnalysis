# Security Foundation (Phase 1)

## Implemented in Phase 1
- **Centralized Environment Configuration**: Validated via `pydantic-settings`; secrets never hardcoded in source files.
- **Password Hashing Utility**: Argon2id / PBKDF2-ready hashing wrapper (`backend/app/core/security.py`) using `pwdlib` / `passlib` / `argon2-cffi`.
- **CORS Allowlist**: Explicit origin list from `CORS_ORIGINS` (no wildcard `*` with credentials).
- **Request Validation & Error Handling**: Strict Pydantic v2 models; sanitized error payloads in non-debug mode (no stack trace leaks).
- **Security Headers Middleware**: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`.
- **Secret & Data Hygiene**: `.gitignore` excludes `.env`, keys, raw/staging/processed/quarantine datasets, and ML binaries.

## Planned for Upcoming Phases (Not Yet Active)
- Full JWT + rotating refresh session management & Redis revocation
- Mandatory TOTP MFA for franchise/admin accounts
- PostgreSQL Row-Level Security (RLS) policies on private franchise tables
- OWASP Top 10 / API Top 10 / ASVS / ZAP testing
