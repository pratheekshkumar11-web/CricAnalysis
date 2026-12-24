"""Phase 5 Machine Learning, Model Registry, Archetypes, Reliability & Comparison Endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.database.session import get_db_session
from app.models import MLModelRegistry, MLTrainingRun, Player, PlayerArchetype
from app.schemas.ml import (
    ArchetypesResponse,
    ComputeReliabilityRequest,
    ComputeReliabilityResponse,
    DataAuditResponse,
    DeliveryPredictRequest,
    DeliveryPredictResponse,
    ModelRegistryOut,
    ModelReviewRequest,
    PlayerArchetypeOut,
    PlayerComparisonResponse,
    PlayerReliabilitySummaryResponse,
    SimilarPlayersResponse,
    TrainPipelineRequest,
    TrainingRunOut,
)
from app.services.ml_service import (
    audit_database_ml_readiness,
    compare_players_side_by_side,
    compute_and_store_reliability,
    execute_ml_training_run,
    get_player_reliability_summary,
    predict_delivery_from_registry,
    review_registered_model,
)

router = APIRouter(prefix="/ml", tags=["Machine Learning & Reliability Engine"])


@router.get("/audit", response_model=DataAuditResponse, summary="Audit real database readiness before ML training")
async def get_ml_data_audit(
    format_code: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> DataAuditResponse:
    return DataAuditResponse(**(await audit_database_ml_readiness(session, format_code=format_code)))


@router.post("/train", response_model=TrainingRunOut, summary="Run data audit & task-specific ML training pipeline")
async def trigger_ml_training(
    payload: TrainPipelineRequest,
    session: AsyncSession = Depends(get_db_session),
) -> TrainingRunOut:
    run = await execute_ml_training_run(
        session=session,
        format_code=payload.format_code,
        version_tag=payload.version_tag,
    )
    return TrainingRunOut.model_validate(run)


@router.get("/runs", response_model=list[TrainingRunOut], summary="List ML training & data-audit runs")
async def list_training_runs(
    limit: int = Query(default=25, ge=1, le=100),
    session: AsyncSession = Depends(get_db_session),
) -> list[TrainingRunOut]:
    rows = (
        await session.execute(select(MLTrainingRun).order_by(MLTrainingRun.started_at.desc()).limit(limit))
    ).scalars().all()
    return [TrainingRunOut.model_validate(r) for r in rows]


@router.get("/models", response_model=list[ModelRegistryOut], summary="List candidate, validated, approved & rejected models")
async def list_registered_models(
    task_domain: str | None = Query(default=None),
    model_status: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> list[ModelRegistryOut]:
    stmt = select(MLModelRegistry).order_by(
        MLModelRegistry.task_domain.asc(),
        MLModelRegistry.task_name.asc(),
        MLModelRegistry.is_selected.desc(),
        MLModelRegistry.created_at.desc(),
    )
    if task_domain:
        stmt = stmt.where(MLModelRegistry.task_domain == task_domain.upper())
    if model_status:
        stmt = stmt.where(MLModelRegistry.model_status == model_status.upper())
    rows = (await session.execute(stmt)).scalars().all()
    return [ModelRegistryOut.model_validate(r) for r in rows]


@router.post("/models/{model_id}/review", response_model=ModelRegistryOut, summary="Approve or reject a validated model (human gate)")
async def review_model_endpoint(
    model_id: uuid.UUID,
    payload: ModelReviewRequest,
    session: AsyncSession = Depends(get_db_session),
) -> ModelRegistryOut:
    model = await review_registered_model(
        session=session,
        model_id=model_id,
        action=payload.action,
        reason=payload.reason,
    )
    return ModelRegistryOut.model_validate(model)


@router.post("/reliability/compute", response_model=ComputeReliabilityResponse, summary="Compute Empirical Bayes player reliability profiles")
async def compute_reliability_endpoint(
    payload: ComputeReliabilityRequest,
    session: AsyncSession = Depends(get_db_session),
) -> ComputeReliabilityResponse:
    res = await compute_and_store_reliability(session=session, format_code=payload.format_code)
    return ComputeReliabilityResponse(**res)


@router.get("/reliability/{player_id}", response_model=PlayerReliabilitySummaryResponse, summary="Get player quality, reliability, and evidence confidence")
async def get_player_reliability_endpoint(
    player_id: uuid.UUID,
    format_code: str = Query(default="ALL"),
    session: AsyncSession = Depends(get_db_session),
) -> PlayerReliabilitySummaryResponse:
    res = await get_player_reliability_summary(session=session, player_id=player_id, format_code=format_code)
    return PlayerReliabilitySummaryResponse(**res)


@router.get("/archetypes", response_model=ArchetypesResponse, summary="List K-Means player archetypes & Isolation Forest anomalies")
async def list_archetypes_endpoint(
    discipline: str | None = Query(default=None),
    anomalies_only: bool = Query(default=False),
    session: AsyncSession = Depends(get_db_session),
) -> ArchetypesResponse:
    stmt = (
        select(PlayerArchetype, Player.canonical_name)
        .join(Player, PlayerArchetype.player_id == Player.id)
        .order_by(PlayerArchetype.is_anomaly.desc(), PlayerArchetype.anomaly_score.desc().nulls_last())
    )
    if discipline:
        stmt = stmt.where(PlayerArchetype.discipline == discipline.upper())
    if anomalies_only:
        stmt = stmt.where(PlayerArchetype.is_anomaly.is_(True))
    rows = (await session.execute(stmt)).all()
    if not rows:
        return ArchetypesResponse(
            status="AWAITING_DATA",
            message="No K-Means archetypes or anomaly profiles computed yet. Train pipeline once sufficient real data is ingested.",
            items=[],
        )
    out = [
        PlayerArchetypeOut(
            id=a.id,
            player_id=a.player_id,
            canonical_name=name,
            format_code=a.format_code,
            discipline=a.discipline,
            training_run_id=a.training_run_id,
            cluster_id=a.cluster_id,
            archetype_label=a.archetype_label,
            silhouette_contribution=a.silhouette_contribution,
            feature_vector=a.feature_vector,
            neighbors=a.neighbors,
            is_anomaly=a.is_anomaly,
            anomaly_score=a.anomaly_score,
            anomaly_reasons=a.anomaly_reasons,
        )
        for a, name in rows
    ]
    return ArchetypesResponse(status="READY", message=None, items=out)


@router.get("/similar/{player_id}", response_model=SimilarPlayersResponse, summary="Retrieve KNN-similar players for scouting comparison")
async def get_similar_players_endpoint(
    player_id: uuid.UUID,
    discipline: str = Query(default="BATTING"),
    session: AsyncSession = Depends(get_db_session),
) -> SimilarPlayersResponse:
    disc = discipline.upper()
    row = (
        await session.execute(
            select(PlayerArchetype)
            .where(PlayerArchetype.player_id == player_id, PlayerArchetype.discipline == disc)
            .order_by(PlayerArchetype.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None or not row.neighbors:
        return SimilarPlayersResponse(
            status="AWAITING_DATA",
            player_id=player_id,
            discipline=disc,
            message="No KNN similarity neighbors indexed yet for this player.",
            neighbors=[],
        )
    nbr_ids = [uuid.UUID(n["player_id"]) for n in row.neighbors]
    name_map = {
        str(pid): cname
        for pid, cname in (
            await session.execute(select(Player.id, Player.canonical_name).where(Player.id.in_(nbr_ids)))
        ).all()
    }
    enriched = [
        {**n, "canonical_name": name_map.get(n["player_id"], "Unknown")}
        for n in row.neighbors
    ]
    return SimilarPlayersResponse(
        status="READY",
        player_id=player_id,
        discipline=disc,
        message=None,
        neighbors=enriched,
    )


@router.post("/predict/delivery", response_model=DeliveryPredictResponse, summary="Predict delivery outcome using approved ML models (or honest Phase 4 baseline)")
async def predict_delivery_endpoint(
    payload: DeliveryPredictRequest,
    session: AsyncSession = Depends(get_db_session),
) -> DeliveryPredictResponse:
    res = await predict_delivery_from_registry(session=session, features_dict=payload.model_dump())
    return DeliveryPredictResponse(**res)


@router.get("/compare", response_model=PlayerComparisonResponse, summary="Compare 2 to 3 players side-by-side with reliability & CI disparity warnings")
async def compare_players_endpoint(
    player_ids: str = Query(..., description="Comma-separated list of 2 or 3 player UUIDs"),
    format_code: str = Query(default="ALL"),
    session: AsyncSession = Depends(get_db_session),
) -> PlayerComparisonResponse:
    try:
        parsed_ids = [uuid.UUID(p.strip()) for p in player_ids.split(",") if p.strip()]
    except ValueError as exc:
        raise AppError("Invalid UUID in player_ids query parameter.", code="INVALID_UUID", status_code=400) from exc
    res = await compare_players_side_by_side(session=session, player_ids=parsed_ids, format_code=format_code)
    return PlayerComparisonResponse(**res)
