# CricAnalysis — Cricket Auction Intelligence Platform

An evidence-based, multi-format cricket analytics, pressure evaluation, player reliability, and franchise auction decision-support platform.

> **Current Phase:** Phase 1 — Project Foundation & System Architecture  
> **Note:** Phase 1 establishes the full-stack application shell, PostgreSQL/Alembic foundation, security baseline, structured logging, health checks, and editorial UI layout. No mock player statistics or unvalidated ML predictions are generated.

## Directory Structure

> Note: The workspace root `CricAnalysis/` maps 1:1 to the `cricket-auction-intelligence/` blueprint layout.

- `frontend/` — Next.js (App Router), React, TypeScript, Tailwind CSS, Recharts
- `backend/` — Python, FastAPI, Pydantic, SQLAlchemy (async), Alembic, DuckDB/Parquet, Pandas/NumPy
- `data/` — Local analytical lakehouse folders (`raw/`, `staging/`, `processed/`, `quarantine/`, `sample/`)
- `ml/` — ML feature definitions, model registry artifacts, evaluation scripts, pipelines (activated in Phase 4)
- `docs/` — Architecture, database, API, and security documentation
- `scripts/` — Helper operational scripts
- `docker/` — Container build files for backend and frontend

## Quick Start (Local Development)

1. Copy `.env.example` to `.env` and fill in `SECRET_KEY` and `DATABASE_URL` / `SYNC_DATABASE_URL`.
2. Ensure PostgreSQL is running locally (or via Docker Compose).
3. Run backend migrations and start FastAPI (`uvicorn app.main:app --reload`).
4. Install frontend dependencies (`npm install`) and start Next.js (`npm run dev`).

See `docs/` for detailed phase documentation.
