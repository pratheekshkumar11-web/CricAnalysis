# Phase 1 API Contract

Base URL: `${BACKEND_URL}/api/v1` (plus `/health` root probe).

## Endpoints
- `GET /health` — Lightweight liveness & PostgreSQL + DuckDB connectivity check.
- `GET /api/v1/system/health` — Detailed system health status, environment, database connectivity, and analytical storage status.
- `GET /api/v1/system/overview` — Live database record counts (players, matches, competitions, seasons, ingestion jobs, organizations) and module readiness status (no fabricated stats).
- `GET /api/v1/system/modules` — Phase readiness matrix for all platform modules.

Interactive OpenAPI documentation is available at `/docs` and `/redoc` (disabled automatically in `production` unless explicitly enabled).
