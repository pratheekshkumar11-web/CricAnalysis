"""Derives and persists pre-delivery match states & BPS/WPS without mutating raw deliveries."""

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Delivery, DeliveryMatchState, Innings, Match, PressureConfig
from app.services.match_state_engine import reconstruct_innings_states
from app.services.pressure_engine import PressureSettings, calculate_delivery_pressure

UPSERT_BATCH_SIZE = 1000


async def load_active_pressure_settings(
    session: AsyncSession, format_code: str = "ALL"
) -> PressureSettings:
    """Load active versioned PressureConfig from DB, falling back to default 4.0.0."""
    cfg = (
        await session.execute(
            select(PressureConfig)
            .where(PressureConfig.is_active.is_(True), PressureConfig.format_code == format_code)
            .limit(1)
        )
    ).scalar_one_or_none()
    if not cfg and format_code != "ALL":
        cfg = (
            await session.execute(
                select(PressureConfig)
                .where(PressureConfig.is_active.is_(True), PressureConfig.format_code == "ALL")
                .limit(1)
            )
        ).scalar_one_or_none()
    if not cfg:
        return PressureSettings()

    thresholds = {
        k: (float(v[0]), float(v[1])) for k, v in (cfg.tier_thresholds or {}).items() if len(v) == 2
    }
    return PressureSettings(
        version=cfg.version,
        bps_weights={k: float(v) for k, v in (cfg.bps_weights or {}).items()},
        wps_weights={k: float(v) for k, v in (cfg.wps_weights or {}).items()},
        tier_thresholds=thresholds or None,
    )


async def compute_and_store_match_states(
    session: AsyncSession,
    match_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Compute pre-delivery match states & BPS/WPS for a match or all matches."""
    match_stmt = select(Match)
    if match_id is not None:
        match_stmt = match_stmt.where(Match.id == match_id)

    matches = list((await session.execute(match_stmt)).scalars().all())
    if not matches:
        return {"matches_processed": 0, "deliveries_processed": 0, "calculation_version": "4.0.0"}

    default_settings = await load_active_pressure_settings(session, "ALL")
    total_deliveries = 0
    parquet_rows: list[dict[str, Any]] = []
    now_ts = datetime.now(timezone.utc)

    for match in matches:
        cfg = await load_active_pressure_settings(session, match.format_code)
        innings_list = list(
            (
                await session.execute(
                    select(Innings)
                    .where(Innings.match_id == match.id)
                    .order_by(Innings.innings_number.asc())
                )
            )
            .scalars()
            .all()
        )
        innings_1_runs: int | None = None
        for inn in innings_list:
            if inn.innings_number == 1:
                innings_1_runs = inn.total_runs

            deliveries = list(
                (
                    await session.execute(
                        select(Delivery)
                        .where(Delivery.innings_id == inn.id)
                        .order_by(Delivery.over_number.asc(), Delivery.ball_sequence.asc())
                    )
                )
                .scalars()
                .all()
            )
            if not deliveries:
                continue

            # Infer chase target for 2nd innings in limited-overs matches when target_runs wasn't stored
            effective_target = inn.target_runs
            if (
                effective_target is None
                and inn.innings_number == 2
                and innings_1_runs is not None
                and match.format_code not in {"TEST", "FC"}
            ):
                effective_target = innings_1_runs + 1

            raw_dicts = [
                {
                    "id": d.id,
                    "over_number": d.over_number,
                    "ball_sequence": d.ball_sequence,
                    "total_runs": d.total_runs,
                    "is_legal_ball": d.is_legal_ball,
                    "is_wicket": d.is_wicket,
                    "source_id": d.source_id,
                    "ingestion_job_id": d.ingestion_job_id,
                }
                for d in deliveries
            ]
            states = reconstruct_innings_states(
                deliveries=raw_dicts,
                format_code=match.format_code,
                innings_number=inn.innings_number,
                target_runs=effective_target,
                scheduled_legal_balls=match.scheduled_legal_balls,
            )

            upsert_rows: list[dict[str, Any]] = []
            for d_obj, st in zip(deliveries, states):
                ev = calculate_delivery_pressure(st, cfg)
                row_dict = {
                    "id": uuid.uuid4(),
                    "created_at": now_ts,
                    "updated_at": now_ts,
                    "delivery_id": d_obj.id,
                    "match_id": match.id,
                    "innings_id": inn.id,
                    "format_code": st.format_code,
                    "competition_id": match.competition_id,
                    "season_id": match.season_id,
                    "current_score": st.current_score,
                    "wickets_lost": st.wickets_lost,
                    "balls_bowled": st.balls_bowled,
                    "balls_remaining": st.balls_remaining,
                    "wickets_remaining": st.wickets_remaining,
                    "scheduled_balls": st.scheduled_balls,
                    "target_runs": st.target_runs,
                    "runs_required": st.runs_required,
                    "current_run_rate": st.current_run_rate,
                    "required_run_rate": st.required_run_rate,
                    "expected_par_score": st.expected_par_score,
                    "innings_phase": st.innings_phase,
                    "prev_over_runs": st.prev_over_runs,
                    "prev_over_wickets": st.prev_over_wickets,
                    "match_state_label": st.match_state_label,
                    "win_probability_batting": ev.win_probability_batting,
                    "batter_pressure_score": ev.batter_pressure_score,
                    "bowler_pressure_score": ev.bowler_pressure_score,
                    "bps_components": ev.bps_components,
                    "wps_components": ev.wps_components,
                    "batter_pressure_tier": ev.batter_pressure_tier,
                    "bowler_pressure_tier": ev.bowler_pressure_tier,
                    "expected_runs": ev.expected_runs,
                    "expected_wicket_prob": ev.expected_wicket_prob,
                    "calculation_version": cfg.version,
                    "source_id": d_obj.source_id or match.source_id,
                    "ingestion_job_id": d_obj.ingestion_job_id or match.ingestion_job_id,
                }
                upsert_rows.append(row_dict)
                parquet_rows.append(
                    {
                        "delivery_id": str(d_obj.id),
                        "match_id": str(match.id),
                        "innings_id": str(inn.id),
                        "format_code": st.format_code,
                        "innings_number": st.innings_number,
                        "over_number": st.over_number,
                        "ball_sequence": st.ball_sequence,
                        "current_score": st.current_score,
                        "wickets_lost": st.wickets_lost,
                        "balls_bowled": st.balls_bowled,
                        "balls_remaining": st.balls_remaining,
                        "target_runs": st.target_runs,
                        "required_run_rate": st.required_run_rate,
                        "innings_phase": st.innings_phase,
                        "batter_pressure_score": ev.batter_pressure_score,
                        "bowler_pressure_score": ev.bowler_pressure_score,
                        "batter_pressure_tier": ev.batter_pressure_tier,
                        "bowler_pressure_tier": ev.bowler_pressure_tier,
                        "calculation_version": cfg.version,
                    }
                )

            for i in range(0, len(upsert_rows), UPSERT_BATCH_SIZE):
                chunk = upsert_rows[i : i + UPSERT_BATCH_SIZE]
                stmt = pg_insert(DeliveryMatchState).values(chunk)
                stmt = stmt.on_conflict_do_update(
                    constraint="uq_delivery_match_states_delivery_id",
                    set_={
                        "updated_at": stmt.excluded.updated_at,
                        "current_score": stmt.excluded.current_score,
                        "wickets_lost": stmt.excluded.wickets_lost,
                        "balls_bowled": stmt.excluded.balls_bowled,
                        "balls_remaining": stmt.excluded.balls_remaining,
                        "wickets_remaining": stmt.excluded.wickets_remaining,
                        "scheduled_balls": stmt.excluded.scheduled_balls,
                        "target_runs": stmt.excluded.target_runs,
                        "runs_required": stmt.excluded.runs_required,
                        "current_run_rate": stmt.excluded.current_run_rate,
                        "required_run_rate": stmt.excluded.required_run_rate,
                        "expected_par_score": stmt.excluded.expected_par_score,
                        "innings_phase": stmt.excluded.innings_phase,
                        "prev_over_runs": stmt.excluded.prev_over_runs,
                        "prev_over_wickets": stmt.excluded.prev_over_wickets,
                        "match_state_label": stmt.excluded.match_state_label,
                        "win_probability_batting": stmt.excluded.win_probability_batting,
                        "batter_pressure_score": stmt.excluded.batter_pressure_score,
                        "bowler_pressure_score": stmt.excluded.bowler_pressure_score,
                        "bps_components": stmt.excluded.bps_components,
                        "wps_components": stmt.excluded.wps_components,
                        "batter_pressure_tier": stmt.excluded.batter_pressure_tier,
                        "bowler_pressure_tier": stmt.excluded.bowler_pressure_tier,
                        "expected_runs": stmt.excluded.expected_runs,
                        "expected_wicket_prob": stmt.excluded.expected_wicket_prob,
                        "calculation_version": stmt.excluded.calculation_version,
                    },
                )
                await session.execute(stmt)
                total_deliveries += len(chunk)

    await session.commit()

    if parquet_rows and match_id is None:
        settings = get_settings()
        derived_dir = Path(settings.parquet_dir) / "derived_states"
        derived_dir.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(parquet_rows).to_parquet(derived_dir / "delivery_match_states.parquet", index=False)

    return {
        "matches_processed": len(matches),
        "deliveries_processed": total_deliveries,
        "calculation_version": default_settings.version,
    }
