"""Data source provenance, ingestion jobs, schema mappings, quality reports, and identity queue."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UUIDTimestampMixin


class DataSource(Base, UUIDTimestampMixin):
    """Registered manual or permitted automated cricket data provider."""

    __tablename__ = "data_sources"

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)  # MANUAL, API, ARCHIVE
    provider: Mapped[str | None] = mapped_column(String(120), nullable=True)
    license_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    dataset_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    format_scope: Mapped[str | None] = mapped_column(String(40), nullable=True)
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    collection_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    terms_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    connector_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    is_automated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    ingestion_jobs: Mapped[list["IngestionJob"]] = relationship(
        back_populates="data_source", cascade="all, delete-orphan"
    )


class IngestionJob(Base, UUIDTimestampMixin):
    """Tracks immutable file/connector ingestion batches, schemas, and validation metrics."""

    __tablename__ = "ingestion_jobs"

    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )
    data_source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("data_sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_hash_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    raw_storage_uri: Mapped[str | None] = mapped_column(String(500), nullable=True)
    staging_parquet_uri: Mapped[str | None] = mapped_column(String(500), nullable=True)
    quarantine_report_uri: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    detected_mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dataset_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    collection_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="PENDING", index=True
    )
    records_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_valid: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_warning: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_quarantined: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_rejected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_duplicate: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unmatched_players: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unmatched_teams: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_match_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reconciliation_issues: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    column_mapping: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    detected_schema: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    preview_rows: Mapped[list | dict | None] = mapped_column(JSONB, nullable=True)
    quality_report: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    provenance_meta: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    data_source: Mapped["DataSource"] = relationship(back_populates="ingestion_jobs")
    issues: Mapped[list["IngestionIssue"]] = relationship(
        back_populates="ingestion_job", cascade="all, delete-orphan"
    )


class IngestionIssue(Base, UUIDTimestampMixin):
    """Row-level or file-level validation, warning, quarantine, or reconciliation issue."""

    __tablename__ = "ingestion_issues"

    ingestion_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    rule_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    field_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    raw_record: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    ingestion_job: Mapped["IngestionJob"] = relationship(back_populates="issues")


class ExternalSourceMapping(Base, UUIDTimestampMixin):
    """Tracks external entity identifiers and unmatched/resolved status per data source."""

    __tablename__ = "external_source_mappings"
    __table_args__ = (
        UniqueConstraint(
            "data_source_id", "entity_type", "external_key", name="uq_ext_map_source_type_key"
        ),
    )

    data_source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("data_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    external_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    external_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    canonical_entity_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )
    match_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="UNMATCHED", index=True
    )
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


class SourceSchemaMapping(Base, UUIDTimestampMixin):
    """Persisted canonical schema mapping template per data source and dataset type."""

    __tablename__ = "source_schema_mappings"
    __table_args__ = (
        UniqueConstraint(
            "data_source_id", "dataset_type", "schema_version", name="uq_source_schema_ver"
        ),
    )

    data_source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    column_mapping: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class DataQualityReport(Base, UUIDTimestampMixin):
    """Normalized data quality summary persisted per ingestion job."""

    __tablename__ = "data_quality_reports"
    __table_args__ = (
        UniqueConstraint("ingestion_job_id", name="uq_quality_report_job"),
    )

    ingestion_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accepted_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_fields: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unmatched_players: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unmatched_teams: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_match_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reconciliation_issues: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    report_payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class IdentityResolutionQueue(Base, UUIDTimestampMixin):
    """Ambiguous player/entity matches held for explicit manual confirmation."""

    __tablename__ = "identity_resolution_queue"

    data_source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ingestion_job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False, default="PLAYER")
    raw_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    external_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    provisional_player_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="SET NULL"), nullable=True
    )
    raw_attributes: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    candidate_matches: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    resolution_reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", index=True)
    resolved_player_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
