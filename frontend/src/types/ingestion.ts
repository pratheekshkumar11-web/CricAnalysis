export interface DataSource {
  id: string;
  name: string;
  source_type: "MANUAL" | "API" | "ARCHIVE";
  provider: string | null;
  license_name: string | null;
  source_url: string | null;
  dataset_type: string | null;
  format_scope: string | null;
  schema_version: string;
  collection_date: string | null;
  terms_notes: string | null;
  connector_type: string | null;
  is_automated: boolean;
  is_active: boolean;
  created_at: string;
}

export interface DataSourceCreateInput {
  name: string;
  source_type: "MANUAL" | "API" | "ARCHIVE";
  provider?: string;
  license_name?: string;
  source_url?: string;
  dataset_type?: string;
  format_scope?: string;
  schema_version?: string;
  collection_date?: string;
  terms_notes?: string;
}

export interface DatasetSchemaSpec {
  dataset_type: string;
  label: string;
  required_fields: string[];
  optional_fields: string[];
  field_descriptions: Record<string, string>;
}

export interface DetectedColumnSchema {
  source_column: string;
  inferred_dtype: string;
  suggested_canonical: string | null;
  confidence: "high" | "medium" | "low" | "unmapped";
  sample_values: string[];
}

export interface DetectedSchemaSummary {
  detected_dataset_type: string | null;
  confidence_score: number;
  requires_manual_mapping: boolean;
  missing_required_fields: string[];
  columns: DetectedColumnSchema[];
  candidate_scores: Record<string, number>;
}

export interface QualityReportSummary {
  total_rows: number;
  accepted_rows: number;
  warning_rows: number;
  rejected_rows: number;
  quarantined_rows: number;
  duplicate_rows: number;
  missing_fields_count: number;
  unmatched_players: number;
  unmatched_teams: number;
  missing_match_records: number;
  reconciliation_issues: number;
}

export interface IngestionIssue {
  id: string;
  row_number: number | null;
  severity: string;
  rule_code: string;
  field_name: string | null;
  message: string;
  raw_record: Record<string, unknown> | null;
  created_at: string;
}

export interface IngestionJob {
  id: string;
  batch_id: string | null;
  data_source_id: string;
  file_name: string;
  file_hash_sha256: string | null;
  file_size_bytes: number;
  detected_mime_type: string | null;
  dataset_type: string | null;
  schema_version: string;
  collection_date: string | null;
  status: string;
  records_total: number;
  records_valid: number;
  records_warning: number;
  records_quarantined: number;
  records_rejected: number;
  records_duplicate: number;
  unmatched_players: number;
  unmatched_teams: number;
  missing_match_records: number;
  reconciliation_issues: number;
  column_mapping: Record<string, string> | null;
  detected_schema: DetectedSchemaSummary | null;
  preview_rows: Record<string, unknown>[] | null;
  quality_report: QualityReportSummary | null;
  provenance_meta: Record<string, unknown> | null;
  error_summary: string | null;
  confirmed_at: string | null;
  created_at: string;
  updated_at: string;
  issues?: IngestionIssue[];
}

export interface UploadBatchResponse {
  batch_id: string;
  jobs: IngestionJob[];
}

export interface ImportConfirmResponse {
  job_id: string;
  status: string;
  committed_records: number;
  skipped_duplicates: number;
  unmatched_players: number;
  unmatched_teams: number;
  parquet_written: string | null;
  message: string;
}

export interface ConnectorDescriptor {
  key: string;
  name: string;
  provider: string;
  configured: boolean;
  license_note: string;
  configuration_hint: string;
}
