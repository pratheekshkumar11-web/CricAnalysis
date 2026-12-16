"""Phase 2 Data Ingestion, Schema Mapping, Validation, Sources, and Reports API."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db_session
from app.schemas.ingestion import (
    ColumnRemapRequest,
    ConnectorDescriptor,
    ConnectorSyncRequest,
    DataSourceCreate,
    DataSourceOut,
    DatasetSchemaSpecOut,
    ImportConfirmRequest,
    ImportConfirmResponse,
    IngestionIssueOut,
    IngestionJobDetailOut,
    IngestionJobOut,
    UploadBatchResponse,
)
from app.services.connector_framework import list_connectors
from app.services.ingestion_service import (
    confirm_job_import,
    create_data_source,
    generate_error_report_bytes,
    get_ingestion_job_detail,
    handle_file_uploads,
    list_data_sources,
    list_ingestion_jobs,
    remap_and_revalidate_job,
    sync_permitted_connector,
)
from app.services.schema_registry import list_schema_specs

router = APIRouter(prefix="/ingestion", tags=["Data Ingestion & Management"])


@router.get(
    "/schemas",
    response_model=list[DatasetSchemaSpecOut],
    summary="List canonical dataset schemas",
)
async def get_schema_specifications() -> list[DatasetSchemaSpecOut]:
    """Return required and optional canonical fields for all 10 cricket dataset types."""
    return list_schema_specs()


@router.get(
    "/sources",
    response_model=list[DataSourceOut],
    summary="List registered data sources",
)
async def get_sources(
    session: AsyncSession = Depends(get_db_session),
) -> list[DataSourceOut]:
    sources = await list_data_sources(session)
    return [DataSourceOut.model_validate(s) for s in sources]


@router.post(
    "/sources",
    response_model=DataSourceOut,
    status_code=201,
    summary="Register a manual or permitted automated data source",
)
async def register_source(
    payload: DataSourceCreate,
    session: AsyncSession = Depends(get_db_session),
) -> DataSourceOut:
    source = await create_data_source(session, payload)
    return DataSourceOut.model_validate(source)


@router.get(
    "/connectors",
    response_model=list[ConnectorDescriptor],
    summary="List automated collection connectors and readiness",
)
async def get_connectors() -> list[ConnectorDescriptor]:
    return list_connectors()


@router.post(
    "/connectors/{connector_key}/sync",
    response_model=IngestionJobOut,
    summary="Trigger permitted incremental connector sync",
)
async def trigger_connector_sync(
    connector_key: str,
    payload: ConnectorSyncRequest,
    session: AsyncSession = Depends(get_db_session),
) -> IngestionJobOut:
    job = await sync_permitted_connector(
        session,
        connector_key=connector_key,
        dataset_url=payload.dataset_url,
        collection_date=payload.collection_date,
    )
    return IngestionJobOut.model_validate(job)


@router.post(
    "/upload",
    response_model=UploadBatchResponse,
    status_code=201,
    summary="Upload one or multiple cricket dataset files (CSV, XLSX, JSON, ZIP)",
)
async def upload_datasets(
    files: list[UploadFile] = File(...),
    source_id: uuid.UUID | None = Form(default=None),
    dataset_type: str | None = Form(default=None),
    collection_date: date | None = Form(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> UploadBatchResponse:
    batch_id, jobs = await handle_file_uploads(
        session=session,
        files=files,
        source_id=source_id,
        forced_dataset_type=dataset_type or None,
        collection_date=collection_date,
    )
    return UploadBatchResponse(
        batch_id=batch_id,
        jobs=[IngestionJobOut.model_validate(j) for j in jobs],
    )


@router.get(
    "/jobs",
    response_model=list[IngestionJobOut],
    summary="List ingestion job history",
)
async def get_jobs(
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db_session),
) -> list[IngestionJobOut]:
    jobs = await list_ingestion_jobs(session, limit=limit)
    return [IngestionJobOut.model_validate(j) for j in jobs]


@router.get(
    "/jobs/{job_id}",
    response_model=IngestionJobDetailOut,
    summary="Inspect ingestion job, preview, detected schema, and validation issues",
)
async def get_job_detail(
    job_id: uuid.UUID,
    session: AsyncSession = Depends(get_db_session),
) -> IngestionJobDetailOut:
    job, issues = await get_ingestion_job_detail(session, job_id)
    out = IngestionJobOut.model_validate(job).model_dump()
    out["issues"] = [IngestionIssueOut.model_validate(i) for i in issues]
    return IngestionJobDetailOut(**out)


@router.post(
    "/jobs/{job_id}/remap",
    response_model=IngestionJobOut,
    summary="Apply manual column mapping and re-validate dataset",
)
async def remap_job_columns(
    job_id: uuid.UUID,
    payload: ColumnRemapRequest,
    session: AsyncSession = Depends(get_db_session),
) -> IngestionJobOut:
    job = await remap_and_revalidate_job(session, job_id, payload)
    return IngestionJobOut.model_validate(job)


@router.post(
    "/jobs/{job_id}/confirm",
    response_model=ImportConfirmResponse,
    summary="Confirm and commit validated staged records into canonical storage",
)
async def confirm_job(
    job_id: uuid.UUID,
    payload: ImportConfirmRequest,
    session: AsyncSession = Depends(get_db_session),
) -> ImportConfirmResponse:
    return await confirm_job_import(session, job_id, allow_partial=payload.allow_partial)


@router.get(
    "/jobs/{job_id}/errors/download",
    summary="Download validation and quarantine error report (CSV or JSON)",
)
async def download_job_errors(
    job_id: uuid.UUID,
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    content, media_type, filename = await generate_error_report_bytes(
        session, job_id, fmt=format
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
