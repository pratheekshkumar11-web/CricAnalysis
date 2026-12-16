"""Pydantic schemas for Phase 2 data ingestion, schema detection, validation, and provenance."""

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ImportStatus = Literal[
    "PENDING",
    "AWAITING_MAPPING",
    "VALIDATED",
    "VALID_WITH_WARNINGS",
    "PARTIAL",
    "QUARANTINED",
    "REJECTED",
    "IMPORTED",
]

DatasetType = Literal[
    "competitions",
    "teams",
    "players",
    "matches",
    "innings",
    "ball_by_ball",
    "playing_xi",
    "scorecards",
    "player_statistics",
    "auction_lists",
]


class DataSourceCreate(BaseModel):
    """Payload to register a manual or permitted automated data source."""

    name: str = Field(..., min_length=2, max_length=120)
    source_type: Literal["MANUAL", "API", "ARCHIVE"] = "MANUAL"
    provider: str | None = Field(default=None, max_length=120)
    license_name: str | None = Field(default=None, max_length=120)
    source_url: str | None = Field(default=None, max_length=500)
    dataset_type: str | None = Field(default=None, max_length=60)
    format_scope: str | None = Field(default=None, max_length=40)
    schema_version: str = Field(default="1.0", max_length=32)
    collection_date: date | None = None
    terms_notes: str | None = None
    connector_type: str | None = Field(default=None, max_length=60)
    is_automated: bool = False


class DataSourceOut(BaseModel):
    """Registered data source representation."""

    id: uuid.UUID
    name: str
    source_type: str
    provider: str | None = None
    license_name: str | None = None
    source_url: str | None = None
    dataset_type: str | None = None
    format_scope: str | None = None
    schema_version: str
    collection_date: date | None = None
    terms_notes: str | None = None
    connector_type: str | None = None
    is_automated: bool
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class DetectedColumnSchema(BaseModel):
    """Schema detection result for a single source column."""

    source_column: str
    inferred_dtype: str
    suggested_canonical: str | None = None
    confidence: Literal["high", "medium", "low", "unmapped"]
    sample_values: list[str] = Field(default_factory=list)


class DatasetSchemaSpecOut(BaseModel):
    """Canonical schema contract for a supported dataset type."""

    dataset_type: str
    label: str
    required_fields: list[str]
    optional_fields: list[str]
    field_descriptions: dict[str, str]


class DetectedSchemaSummary(BaseModel):
    """Full schema detection summary for an uploaded dataset."""

    detected_dataset_type: str | None = None
    confidence_score: float = 0.0
    requires_manual_mapping: bool = False
    missing_required_fields: list[str] = Field(default_factory=list)
    columns: list[DetectedColumnSchema] = Field(default_factory=list)
    candidate_scores: dict[str, float] = Field(default_factory=dict)


class QualityReportSummary(BaseModel):
    """Data quality summary metrics for an ingestion job."""

    total_rows: int = 0
    accepted_rows: int = 0
    warning_rows: int = 0
    rejected_rows: int = 0
    quarantined_rows: int = 0
    duplicate_rows: int = 0
    missing_fields_count: int = 0
    unmatched_players: int = 0
    unmatched_teams: int = 0
    missing_match_records: int = 0
    reconciliation_issues: int = 0


class IngestionIssueOut(BaseModel):
    """Single validation, warning, quarantine, or reconciliation issue."""

    id: uuid.UUID
    row_number: int | None = None
    severity: str
    rule_code: str
    field_name: str | None = None
    message: str
    raw_record: dict[str, Any] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class IngestionJobOut(BaseModel):
    """Complete ingestion job record with schema, preview, and quality metrics."""

    id: uuid.UUID
    batch_id: uuid.UUID | None = None
    data_source_id: uuid.UUID
    file_name: str
    file_hash_sha256: str | None = None
    file_size_bytes: int = 0
    detected_mime_type: str | None = None
    dataset_type: str | None = None
    schema_version: str
    collection_date: date | None = None
    status: str
    records_total: int = 0
    records_valid: int = 0
    records_warning: int = 0
    records_quarantined: int = 0
    records_rejected: int = 0
    records_duplicate: int = 0
    unmatched_players: int = 0
    unmatched_teams: int = 0
    missing_match_records: int = 0
    reconciliation_issues: int = 0
    column_mapping: dict[str, str] | None = None
    detected_schema: dict[str, Any] | None = None
    preview_rows: list[dict[str, Any]] | None = None
    quality_report: dict[str, Any] | None = None
    provenance_meta: dict[str, Any] | None = None
    error_summary: str | None = None
    confirmed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class IngestionJobDetailOut(IngestionJobOut):
    """Detailed ingestion job including sample validation issues."""

    issues: list[IngestionIssueOut] = Field(default_factory=list)


class UploadBatchResponse(BaseModel):
    """Response returned after uploading one or more files (including ZIP expansion)."""

    batch_id: uuid.UUID
    jobs: list[IngestionJobOut]


class ColumnRemapRequest(BaseModel):
    """Manual dataset type override and source->canonical column mapping."""

    dataset_type: DatasetType
    column_mapping: dict[str, str] = Field(default_factory=dict)


class ImportConfirmRequest(BaseModel):
    """Confirmation payload to commit validated staged records."""

    allow_partial: bool = True
    notes: str | None = None


class ImportConfirmResponse(BaseModel):
    """Outcome of committing validated staged rows into canonical storage."""

    job_id: uuid.UUID
    status: str
    committed_records: int
    skipped_duplicates: int
    unmatched_players: int
    unmatched_teams: int
    parquet_written: str | None = None
    message: str


class ConnectorDescriptor(BaseModel):
    """Descriptor for an optional automated data collection connector."""

    key: str
    name: str
    provider: str
    configured: bool
    license_note: str
    configuration_hint: str


class ConnectorSyncRequest(BaseModel):
    """Trigger an incremental sync from a configured permitted connector."""

    dataset_url: str | None = None
    collection_date: date | None = None
