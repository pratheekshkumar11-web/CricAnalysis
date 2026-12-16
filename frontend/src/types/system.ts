export interface DatabaseHealth {
  connected: boolean;
  engine: string;
  detail: string | null;
}

export interface LakehouseHealth {
  ready: boolean;
  parquet_files: number;
  detail: string | null;
}

export interface HealthResponse {
  status: "healthy" | "degraded";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  database: DatabaseHealth;
  lakehouse: LakehouseHealth;
}

export interface DatabaseCounts {
  players: number;
  matches: number;
  competitions: number;
  seasons: number;
  teams: number;
  deliveries: number;
  ingestion_jobs: number;
  organizations: number;
}

export interface ModuleReadiness {
  key: string;
  name: string;
  route: string;
  phase: number;
  status: "active" | "foundation_ready" | "planned";
  description: string;
}

export interface SystemOverviewResponse {
  database_connected: boolean;
  database_error: string | null;
  counts: DatabaseCounts;
  modules: ModuleReadiness[];
  timestamp: string;
}
