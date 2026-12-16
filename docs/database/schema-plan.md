# Database Architecture & Migration Plan

## Phase 1 Foundation Tables
Alembic manages all schema changes under `backend/alembic/`.

Initial foundational tables (`0001_initial_foundation.py`):
- `organizations`: Franchise / tenant workspaces
- `users`: Platform user accounts (Argon2/bcrypt password hash storage planned, MFA flags)
- `organization_memberships`: Role-based membership linking users to organizations (`organization_id`, `role`)
- `data_sources`: Registered manual and automated cricket data providers with license metadata
- `ingestion_jobs`: File/connector import tracking (`status`, `file_hash`, provenance metadata)
- `competitions`, `seasons`, `teams`, `players`: Canonical shared cricket reference tables
- `matches`, `innings`, `player_appearances`, `deliveries`: Core match and delivery foundation (expanded with full pressure/provenance columns in Phases 2–3)

## Multi-Tenancy Note
Tenant isolation (`organization_id` scoping + PostgreSQL Row-Level Security policies) is structurally planned in Phase 1 and will be enforced and penetration-tested in the Security & Auction phases before private franchise data is stored.
