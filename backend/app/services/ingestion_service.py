"""Orchestration service for Phase 2 multi-format data ingestion and management."""

import csv
import io
import json
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from fastapi import UploadFile
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import (
    DataQualityReport,
    DataSource,
    IngestionIssue,
    IngestionJob,
    SourceSchemaMapping,
)
from app.schemas.ingestion import (
    ColumnRemapRequest,
    DataSourceCreate,
    ImportConfirmResponse,
)
from app.services.connector_framework import validate_connector_ready
from app.services.dataset_validator import (
    IssueDraft,
    validate_dataset,
    write_staging_and_quarantine,
)
from app.services.file_parser import build_preview_rows, parse_raw_payload
from app.services.ingestion_commit import commit_staged_job
from app.services.ingestion_security import (
    compute_sha256,
    extract_supported_from_zip,
    inspect_content_magic,
    read_upload_bounded,
    safe_resolve_under,
    sanitize_filename,
)
from app.services.schema_registry import detect_dataset_schema


async def list_data_sources(session: AsyncSession) -> list[DataSource]:
    """Return all registered data sources newest first."""
    result = await session.execute(select(DataSource).order_by(desc(DataSource.created_at)))
    return list(result.scalars().all())


async def create_data_source(session: AsyncSession, payload: DataSourceCreate) -> DataSource:
    """Register a new manual or automated data source with provenance metadata."""
    existing = (
        await session.execute(select(DataSource).where(DataSource.name == payload.name.strip()))
    ).scalar_one_or_none()
    if existing:
        raise AppError(
            f"Data source '{payload.name}' already exists.",
            code="DUPLICATE_DATA_SOURCE",
            status_code=409,
        )

    source = DataSource(
        name=payload.name.strip(),
        source_type=payload.source_type,
        provider=payload.provider,
        license_name=payload.license_name,
        source_url=payload.source_url,
        dataset_type=payload.dataset_type,
        format_scope=payload.format_scope,
        schema_version=payload.schema_version,
        collection_date=payload.collection_date,
        terms_notes=payload.terms_notes,
        connector_type=payload.connector_type,
        is_automated=payload.is_automated,
    )
    session.add(source)
    await session.commit()
    await session.refresh(source)
    return source


async def get_or_create_default_manual_source(session: AsyncSession) -> DataSource:
    """Ensure a default Manual Upload source exists when caller omits source_id."""
    existing = (
        await session.execute(select(DataSource).where(DataSource.name == "Manual Dataset Upload"))
    ).scalar_one_or_none()
    if existing:
        return existing

    source = DataSource(
        name="Manual Dataset Upload",
        source_type="MANUAL",
        provider="User Uploaded",
        license_name="User Provided",
        schema_version="1.0",
        connector_type="MANUAL",
        is_automated=False,
    )
    session.add(source)
    await session.flush()
    return source


async def _upsert_schema_mapping_and_quality(
    session: AsyncSession,
    job: IngestionJob,
    dataset_type: str | None,
    column_mapping: dict[str, str],
    quality_dict: dict[str, Any],
) -> None:
    """Persist normalized source_schema_mappings and data_quality_reports rows."""
    if dataset_type:
        existing_map = (
            await session.execute(
                select(SourceSchemaMapping).where(
                    SourceSchemaMapping.data_source_id == job.data_source_id,
                    SourceSchemaMapping.dataset_type == dataset_type,
                    SourceSchemaMapping.schema_version == job.schema_version,
                )
            )
        ).scalar_one_or_none()
        if existing_map:
            existing_map.column_mapping = column_mapping
        else:
            session.add(
                SourceSchemaMapping(
                    data_source_id=job.data_source_id,
                    dataset_type=dataset_type,
                    schema_version=job.schema_version,
                    column_mapping=column_mapping,
                )
            )

    existing_rep = (
        await session.execute(
            select(DataQualityReport).where(DataQualityReport.ingestion_job_id == job.id)
        )
    ).scalar_one_or_none()
    if existing_rep:
        existing_rep.total_rows = int(quality_dict.get("total_rows", 0))
        existing_rep.accepted_rows = int(quality_dict.get("accepted_rows", 0))
        existing_rep.rejected_rows = int(quality_dict.get("rejected_rows", 0))
        existing_rep.duplicate_rows = int(quality_dict.get("duplicate_rows", 0))
        existing_rep.missing_fields = int(quality_dict.get("missing_fields_count", 0))
        existing_rep.unmatched_players = int(quality_dict.get("unmatched_players", 0))
        existing_rep.unmatched_teams = int(quality_dict.get("unmatched_teams", 0))
        existing_rep.missing_match_records = int(quality_dict.get("missing_match_records", 0))
        existing_rep.reconciliation_issues = int(quality_dict.get("reconciliation_issues", 0))
        existing_rep.report_payload = quality_dict
    else:
        session.add(
            DataQualityReport(
                ingestion_job_id=job.id,
                total_rows=int(quality_dict.get("total_rows", 0)),
                accepted_rows=int(quality_dict.get("accepted_rows", 0)),
                rejected_rows=int(quality_dict.get("rejected_rows", 0)),
                duplicate_rows=int(quality_dict.get("duplicate_rows", 0)),
                missing_fields=int(quality_dict.get("missing_fields_count", 0)),
                unmatched_players=int(quality_dict.get("unmatched_players", 0)),
                unmatched_teams=int(quality_dict.get("unmatched_teams", 0)),
                missing_match_records=int(quality_dict.get("missing_match_records", 0)),
                reconciliation_issues=int(quality_dict.get("reconciliation_issues", 0)),
                report_payload=quality_dict,
            )
        )


async def _persist_job_issues(
    session: AsyncSession, job_id: uuid.UUID, issues: list[IssueDraft], max_db_rows: int = 500
) -> None:
    """Store validation issues in PostgreSQL (bounded for large files; full log in quarantine JSON)."""
    for issue in issues[:max_db_rows]:
        session.add(
            IngestionIssue(
                ingestion_job_id=job_id,
                row_number=issue.row_number,
                severity=issue.severity,
                rule_code=issue.rule_code,
                field_name=issue.field_name,
                message=issue.message,
                raw_record=issue.raw_record,
            )
        )


async def _process_single_file_bytes(
    session: AsyncSession,
    batch_id: uuid.UUID,
    source: DataSource,
    filename: str,
    payload: bytes,
    mime_type: str,
    forced_dataset_type: str | None = None,
    collection_date: date | None = None,
    archive_parent: str | None = None,
) -> IngestionJob:
    """Store raw bytes immutably, detect schema, validate records, and persist job."""
    settings = get_settings()
    raw_root = Path(settings.raw_data_dir) / str(batch_id)
    raw_root.mkdir(parents=True, exist_ok=True)

    safe_name = sanitize_filename(filename)
    job_id = uuid.uuid4()
    raw_path = safe_resolve_under(Path(settings.raw_data_dir), raw_root / f"{job_id}_{safe_name}")
    raw_path.write_bytes(payload)

    file_hash = compute_sha256(payload)

    # Check if an identical file hash was already imported under this source.
    prior_hash_job = (
        await session.execute(
            select(IngestionJob).where(
                IngestionJob.file_hash_sha256 == file_hash,
                IngestionJob.status == "IMPORTED",
            )
        )
    ).scalar_one_or_none()

    provenance = {
        "provider": source.provider or source.name,
        "source_type": source.source_type,
        "source_url": source.source_url,
        "license_name": source.license_name,
        "archive_parent": archive_parent,
        "original_filename": filename,
        "file_hash_sha256": file_hash,
    }

    job = IngestionJob(
        id=job_id,
        batch_id=batch_id,
        data_source_id=source.id,
        file_name=safe_name,
        file_hash_sha256=file_hash,
        raw_storage_uri=str(raw_path),
        file_size_bytes=len(payload),
        detected_mime_type=mime_type,
        dataset_type=forced_dataset_type,
        schema_version=source.schema_version,
        collection_date=collection_date or source.collection_date,
        status="PENDING",
        provenance_meta=provenance,
    )
    session.add(job)
    await session.flush()

    try:
        df = parse_raw_payload(safe_name, payload)
    except AppError as exc:
        job.status = "REJECTED"
        job.error_summary = exc.message
        job.records_rejected = 1
        issue = IssueDraft(None, "ERROR", exc.code, None, exc.message)
        _, q_uri = write_staging_and_quarantine(
            Path(settings.staging_dir), Path(settings.quarantine_dir), str(job.id), df_empty := __import__("pandas").DataFrame(), [issue]
        )
        job.quarantine_report_uri = q_uri
        await _persist_job_issues(session, job.id, [issue])
        await session.flush()
        return job

    schema_summary = detect_dataset_schema(df, forced_dataset_type=forced_dataset_type)
    suggested_map = {
        c.source_column: c.suggested_canonical
        for c in schema_summary.columns
        if c.suggested_canonical
    }

    validation = await validate_dataset(
        session=session,
        raw_df=df,
        dataset_type=schema_summary.detected_dataset_type,
        column_mapping=suggested_map,
        requires_manual_mapping=schema_summary.requires_manual_mapping,
    )

    if prior_hash_job is not None:
        validation.issues.insert(
            0,
            IssueDraft(
                row_number=None,
                severity="DUPLICATE",
                rule_code="DUPLICATE_FILE_HASH",
                field_name=None,
                message=f"Identical SHA-256 file hash already imported in job {prior_hash_job.id}.",
            ),
        )
        if validation.status == "VALIDATED":
            validation.status = "VALID_WITH_WARNINGS"

    staging_uri, quarantine_uri = write_staging_and_quarantine(
        Path(settings.staging_dir),
        Path(settings.quarantine_dir),
        str(job.id),
        validation.valid_df,
        validation.issues,
    )

    job.dataset_type = schema_summary.detected_dataset_type
    job.status = validation.status
    job.column_mapping = suggested_map
    job.detected_schema = schema_summary.model_dump()
    job.preview_rows = build_preview_rows(df, limit=10)
    job.quality_report = validation.quality.model_dump()
    job.staging_parquet_uri = staging_uri
    job.quarantine_report_uri = quarantine_uri
    job.records_total = validation.quality.total_rows
    job.records_valid = validation.quality.accepted_rows
    job.records_warning = validation.quality.warning_rows
    job.records_quarantined = validation.quality.quarantined_rows
    job.records_rejected = validation.quality.rejected_rows
    job.records_duplicate = validation.quality.duplicate_rows
    job.unmatched_players = validation.quality.unmatched_players
    job.unmatched_teams = validation.quality.unmatched_teams
    job.missing_match_records = validation.quality.missing_match_records
    job.reconciliation_issues = validation.quality.reconciliation_issues
    job.error_summary = validation.error_summary

    await _persist_job_issues(session, job.id, validation.issues)
    await _upsert_schema_mapping_and_quality(
        session,
        job,
        schema_summary.detected_dataset_type,
        suggested_map,
        validation.quality.model_dump(),
    )
    await session.flush()
    return job


async def handle_file_uploads(
    session: AsyncSession,
    files: list[UploadFile],
    source_id: uuid.UUID | None = None,
    forced_dataset_type: str | None = None,
    collection_date: date | None = None,
) -> tuple[uuid.UUID, list[IngestionJob]]:
    """Ingest one or more CSV, XLSX, JSON, or ZIP files into isolated raw & staging layers."""
    settings = get_settings()
    if not files:
        raise AppError("At least one file must be uploaded.", code="NO_FILES_PROVIDED", status_code=400)
    if len(files) > settings.max_files_per_batch:
        raise AppError(
            f"Too many files in one batch (max {settings.max_files_per_batch}).",
            code="BATCH_FILE_LIMIT",
            status_code=400,
        )

    if source_id:
        source = (
            await session.execute(select(DataSource).where(DataSource.id == source_id))
        ).scalar_one_or_none()
        if not source:
            raise AppError("Specified data_source_id not found.", code="SOURCE_NOT_FOUND", status_code=404)
    else:
        source = await get_or_create_default_manual_source(session)

    batch_id = uuid.uuid4()
    created_jobs: list[IngestionJob] = []

    for upload in files:
        orig_name = upload.filename or "dataset.csv"
        raw_bytes = await read_upload_bounded(upload, settings.max_upload_size_bytes)
        try:
            mime = inspect_content_magic(orig_name, raw_bytes)
        except AppError as sec_exc:
            # Quarantine suspicious/invalid file metadata without letting payload near analytics.
            q_dir = Path(settings.quarantine_dir) / "suspicious"
            q_dir.mkdir(parents=True, exist_ok=True)
            safe_q = safe_resolve_under(
                Path(settings.quarantine_dir),
                q_dir / f"{uuid.uuid4()}_{sanitize_filename(orig_name)}.blocked",
            )
            safe_q.write_bytes(raw_bytes)
            job = IngestionJob(
                batch_id=batch_id,
                data_source_id=source.id,
                file_name=sanitize_filename(orig_name),
                file_hash_sha256=compute_sha256(raw_bytes),
                quarantine_report_uri=str(safe_q),
                file_size_bytes=len(raw_bytes),
                dataset_type=forced_dataset_type,
                schema_version=source.schema_version,
                status="REJECTED",
                records_rejected=1,
                error_summary=sec_exc.message,
            )
            session.add(job)
            await session.flush()
            await _persist_job_issues(
                session,
                job.id,
                [IssueDraft(None, "ERROR", sec_exc.code, None, sec_exc.message)],
            )
            created_jobs.append(job)
            continue

        if mime == "application/zip":
            # Store immutable raw ZIP first, then process supported members.
            raw_root = Path(settings.raw_data_dir) / str(batch_id)
            raw_root.mkdir(parents=True, exist_ok=True)
            safe_zip = sanitize_filename(orig_name)
            zip_path = safe_resolve_under(Path(settings.raw_data_dir), raw_root / f"{uuid.uuid4()}_{safe_zip}")
            zip_path.write_bytes(raw_bytes)

            extracted = extract_supported_from_zip(
                safe_zip,
                raw_bytes,
                settings.max_zip_uncompressed_bytes,
                settings.max_files_per_batch,
            )
            for member_name, member_bytes, member_mime in extracted:
                job = await _process_single_file_bytes(
                    session=session,
                    batch_id=batch_id,
                    source=source,
                    filename=member_name,
                    payload=member_bytes,
                    mime_type=member_mime,
                    forced_dataset_type=forced_dataset_type,
                    collection_date=collection_date,
                    archive_parent=safe_zip,
                )
                created_jobs.append(job)
        else:
            job = await _process_single_file_bytes(
                session=session,
                batch_id=batch_id,
                source=source,
                filename=orig_name,
                payload=raw_bytes,
                mime_type=mime,
                forced_dataset_type=forced_dataset_type,
                collection_date=collection_date,
            )
            created_jobs.append(job)

    await session.commit()
    for j in created_jobs:
        await session.refresh(j)
    return batch_id, created_jobs


async def list_ingestion_jobs(session: AsyncSession, limit: int = 50) -> list[IngestionJob]:
    """Return recent ingestion jobs ordered newest first."""
    result = await session.execute(
        select(IngestionJob).order_by(desc(IngestionJob.created_at)).limit(limit)
    )
    return list(result.scalars().all())


async def get_ingestion_job_detail(
    session: AsyncSession, job_id: uuid.UUID
) -> tuple[IngestionJob, list[IngestionIssue]]:
    """Return job details and sample validation issues."""
    job = (
        await session.execute(select(IngestionJob).where(IngestionJob.id == job_id))
    ).scalar_one_or_none()
    if not job:
        raise AppError("Ingestion job not found.", code="JOB_NOT_FOUND", status_code=404)
    issues_res = await session.execute(
        select(IngestionIssue)
        .where(IngestionIssue.ingestion_job_id == job_id)
        .order_by(IngestionIssue.row_number.asc().nullsfirst())
        .limit(200)
    )
    return job, list(issues_res.scalars().all())


async def remap_and_revalidate_job(
    session: AsyncSession, job_id: uuid.UUID, payload: ColumnRemapRequest
) -> IngestionJob:
    """Apply manual dataset type / column mapping and re-run validation on immutable raw file."""
    job = (
        await session.execute(select(IngestionJob).where(IngestionJob.id == job_id))
    ).scalar_one_or_none()
    if not job:
        raise AppError("Ingestion job not found.", code="JOB_NOT_FOUND", status_code=404)
    if job.status == "IMPORTED":
        raise AppError("Imported jobs cannot be remapped.", code="ALREADY_IMPORTED", status_code=409)
    if not job.raw_storage_uri or not Path(job.raw_storage_uri).exists():
        raise AppError("Immutable raw file for this job is missing.", code="RAW_FILE_MISSING", status_code=404)

    settings = get_settings()
    raw_bytes = Path(job.raw_storage_uri).read_bytes()
    df = parse_raw_payload(job.file_name, raw_bytes)
    schema_summary = detect_dataset_schema(
        df,
        forced_dataset_type=payload.dataset_type,
        explicit_mapping=payload.column_mapping,
    )
    effective_map = {
        c.source_column: c.suggested_canonical
        for c in schema_summary.columns
        if c.suggested_canonical
    }

    validation = await validate_dataset(
        session=session,
        raw_df=df,
        dataset_type=payload.dataset_type,
        column_mapping=effective_map,
        requires_manual_mapping=schema_summary.requires_manual_mapping,
    )

    staging_uri, quarantine_uri = write_staging_and_quarantine(
        Path(settings.staging_dir),
        Path(settings.quarantine_dir),
        str(job.id),
        validation.valid_df,
        validation.issues,
    )

    # Clear old DB issues before storing updated ones.
    old_issues = (
        await session.execute(
            select(IngestionIssue).where(IngestionIssue.ingestion_job_id == job.id)
        )
    ).scalars().all()
    for oi in old_issues:
        await session.delete(oi)
    await session.flush()

    job.dataset_type = payload.dataset_type
    job.status = validation.status
    job.column_mapping = effective_map
    job.detected_schema = schema_summary.model_dump()
    job.quality_report = validation.quality.model_dump()
    job.staging_parquet_uri = staging_uri
    job.quarantine_report_uri = quarantine_uri
    job.records_total = validation.quality.total_rows
    job.records_valid = validation.quality.accepted_rows
    job.records_warning = validation.quality.warning_rows
    job.records_quarantined = validation.quality.quarantined_rows
    job.records_rejected = validation.quality.rejected_rows
    job.records_duplicate = validation.quality.duplicate_rows
    job.unmatched_players = validation.quality.unmatched_players
    job.unmatched_teams = validation.quality.unmatched_teams
    job.missing_match_records = validation.quality.missing_match_records
    job.reconciliation_issues = validation.quality.reconciliation_issues
    job.error_summary = validation.error_summary

    await _persist_job_issues(session, job.id, validation.issues)
    await _upsert_schema_mapping_and_quality(
        session,
        job,
        payload.dataset_type,
        effective_map,
        validation.quality.model_dump(),
    )
    await session.commit()
    await session.refresh(job)
    return job


async def confirm_job_import(
    session: AsyncSession, job_id: uuid.UUID, allow_partial: bool = True
) -> ImportConfirmResponse:
    """Commit validated staged rows to PostgreSQL + Parquet lakehouse."""
    job = (
        await session.execute(select(IngestionJob).where(IngestionJob.id == job_id))
    ).scalar_one_or_none()
    if not job:
        raise AppError("Ingestion job not found.", code="JOB_NOT_FOUND", status_code=404)
    result = await commit_staged_job(session, job, allow_partial=allow_partial)
    return ImportConfirmResponse(**result)


async def generate_error_report_bytes(
    session: AsyncSession, job_id: uuid.UUID, fmt: str = "csv"
) -> tuple[bytes, str, str]:
    """Build a downloadable CSV or JSON error/quarantine report for a job."""
    job = (
        await session.execute(select(IngestionJob).where(IngestionJob.id == job_id))
    ).scalar_one_or_none()
    if not job:
        raise AppError("Ingestion job not found.", code="JOB_NOT_FOUND", status_code=404)

    issues_payload: list[dict[str, Any]] = []
    if job.quarantine_report_uri and Path(job.quarantine_report_uri).exists() and job.quarantine_report_uri.endswith(".json"):
        issues_payload = json.loads(Path(job.quarantine_report_uri).read_text(encoding="utf-8"))
    else:
        db_issues = (
            await session.execute(
                select(IngestionIssue)
                .where(IngestionIssue.ingestion_job_id == job_id)
                .order_by(IngestionIssue.row_number.asc().nullsfirst())
            )
        ).scalars().all()
        issues_payload = [
            {
                "row_number": i.row_number,
                "severity": i.severity,
                "rule_code": i.rule_code,
                "field_name": i.field_name,
                "message": i.message,
                "raw_record": i.raw_record,
            }
            for i in db_issues
        ]

    base_name = Path(job.file_name).stem
    if fmt == "json":
        return (
            json.dumps(
                {"job_id": str(job.id), "file_name": job.file_name, "issues": issues_payload},
                indent=2,
            ).encode("utf-8"),
            "application/json",
            f"{base_name}_error_report.json",
        )

    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=["row_number", "severity", "rule_code", "field_name", "message", "raw_record"],
    )
    writer.writeheader()
    for row in issues_payload:
        writer.writerow(
            {
                "row_number": row.get("row_number"),
                "severity": row.get("severity"),
                "rule_code": row.get("rule_code"),
                "field_name": row.get("field_name"),
                "message": row.get("message"),
                "raw_record": json.dumps(row.get("raw_record")) if row.get("raw_record") else "",
            }
        )
    return buf.getvalue().encode("utf-8"), "text/csv", f"{base_name}_error_report.csv"


async def sync_permitted_connector(
    session: AsyncSession,
    connector_key: str,
    dataset_url: str | None = None,
    collection_date: date | None = None,
) -> IngestionJob:
    """Fetch permitted dataset incrementally via configured connector (no scraping)."""
    connector = validate_connector_ready(connector_key)
    settings = get_settings()

    target_url = dataset_url
    headers: dict[str, str] = {"User-Agent": "CricAnalysis-Ingestion/0.2"}
    if connector_key == "cricsheet_archive":
        if not target_url:
            raise AppError(
                "Provide a specific permitted archive file URL under CRICSHEET_ARCHIVE_BASE_URL.",
                code="MISSING_DATASET_URL",
                status_code=400,
            )
        if not target_url.startswith(settings.cricsheet_archive_base_url.rstrip("/")):
            raise AppError(
                "Target URL does not match configured CRICSHEET_ARCHIVE_BASE_URL.",
                code="URL_NOT_PERMITTED",
                status_code=400,
            )
    elif connector_key == "licensed_cricket_api":
        target_url = target_url or settings.cricket_api_base_url
        headers["Authorization"] = f"Bearer {settings.cricket_api_key}"

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(target_url, headers=headers)
        if resp.status_code >= 400:
            raise AppError(
                f"Connector '{connector.name}' upstream returned HTTP {resp.status_code}.",
                code="UPSTREAM_CONNECTOR_ERROR",
                status_code=502,
            )
        content = resp.content

    filename = sanitize_filename(Path(target_url.split("?")[0]).name or f"{connector_key}.json")
    mime = inspect_content_magic(filename, content)

    source = (
        await session.execute(select(DataSource).where(DataSource.connector_type == connector_key))
    ).scalar_one_or_none()
    if not source:
        source = DataSource(
            name=connector.name,
            source_type="API" if connector_key == "licensed_cricket_api" else "ARCHIVE",
            provider=connector.provider,
            license_name=connector.license_note,
            source_url=target_url,
            connector_type=connector_key,
            is_automated=True,
        )
        session.add(source)
        await session.flush()

    job = await _process_single_file_bytes(
        session=session,
        batch_id=uuid.uuid4(),
        source=source,
        filename=filename,
        payload=content,
        mime_type=mime,
        collection_date=collection_date,
    )
    await session.commit()
    await session.refresh(job)
    return job
