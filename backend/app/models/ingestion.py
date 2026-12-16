"""Data source provenance and ingestion job foundation models."""

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UUIDTimestampMixin


class DataSource(Base, UUIDTimestampMixin):
    """Registered manual or automated cricket data provider with license metadata."""

    __tablename__ = "data_sources"

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)  # MANUAL, API, ARCHIVE
    provider: Mapped[str | None] = mapped_column(String(120), nullable=True)
    license_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    ingestion_jobs: Mapped[list["IngestionJob"]] = relationship(
        back_populates="data_source", cascade="all, delete-orphan"
    )


class IngestionJob(Base, UUIDTimestampMixin):
    """Tracks immutable file/connector ingestion batches and validation status."""

    __tablename__ = "ingestion_jobs"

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
    dataset_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="PENDING", index=True
    )
    records_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_valid: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_quarantined: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    column_mapping: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    data_source: Mapped["DataSource"] = relationship(back_populates="ingestion_jobs")
