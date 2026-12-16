# CricAnalysis System Architecture (Phase 1 Baseline)

## Layers
1. **Presentation Layer (`frontend/`)**: Next.js App Router, React, TypeScript, Tailwind CSS, Recharts. Communicates exclusively with FastAPI over REST (`NEXT_PUBLIC_API_URL`).
2. **Application & API Layer (`backend/app/`)**: FastAPI with Pydantic v2 validation, centralized exception handlers, structured JSON logging, and layered structure (`api/` -> `services/` -> `repositories/` -> `models/`).
3. **Transactional & Multi-Tenant Store (PostgreSQL + Alembic)**: Users, organizations/franchises, memberships, data sources, ingestion jobs, canonical cricket entities, and future private auction tables.
4. **Analytical Lakehouse (`data/` + DuckDB/Parquet)**: Partitioned ball-by-ball storage (`data/processed/`), immutable raw archives (`data/raw/`), and quarantined records (`data/quarantine/`).
5. **Machine Learning Workspace (`ml/`)**: Reserved for Phase 4 (chronological match-grouped validation, SHAP explainability, and reliability calibration).
