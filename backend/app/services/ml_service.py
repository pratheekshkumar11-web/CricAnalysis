"""Service layer bridging PostgreSQL canonical data with the Phase 5 `ml/` package."""

import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import REPO_ROOT, get_settings
from app.core.exceptions import AppError
from app.models import (
    Competition,
    Delivery,
    DeliveryMatchState,
    Innings,
    MLModelRegistry,
    MLTrainingRun,
    Match,
    Player,
    PlayerAppearance,
    PlayerArchetype,
    PlayerBattingStyle,
    PlayerBowlingStyle,
    PlayerReliabilityProfile,
    Season,
    Venue,
)
from app.services.cricket_analytics import get_player_intelligence_analytics
from app.services.cricket_formats import is_bowler_credited_wicket
from app.services.match_state_engine import PreDeliveryState
from app.services.pressure_engine import _baseline_expected_outcomes

# Ensure sibling `ml/` package is importable regardless of uvicorn working directory
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.evaluation.metrics_and_splits import audit_delivery_dataset  # noqa: E402
from ml.evaluation.reliability import (  # noqa: E402
    RELIABILITY_VERSION,
    compute_player_reliability_profiles,
)
from ml.pipelines.training_pipeline import (  # noqa: E402
    load_model_artifact,
    run_training_pipeline,
)


async def _load_delivery_ml_dataframe(
    session: AsyncSession, format_code: str | None = None
) -> tuple[pd.DataFrame, float]:
    """Load validated deliveries joined with Phase 4 derived pre-delivery match states."""
    stmt = (
        select(
            Delivery.id.label("delivery_id"),
            Match.id.label("match_id"),
            Match.match_date.label("match_date"),
            Season.label.label("season_label"),
            Match.format_code.label("format_code"),
            Competition.name.label("competition_name"),
            Venue.canonical_name.label("venue_canonical"),
            Match.venue_name.label("venue_fallback"),
            Innings.innings_number.label("innings_number"),
            Innings.batting_team_id.label("batting_team_id"),
            Innings.bowling_team_id.label("bowling_team_id"),
            Delivery.over_number.label("over_number"),
            Delivery.ball_sequence.label("ball_sequence"),
            Delivery.batter_id.label("batter_id"),
            Delivery.bowler_id.label("bowler_id"),
            Delivery.batter_runs.label("batter_runs"),
            Delivery.extra_runs.label("extra_runs"),
            Delivery.penalty_runs.label("penalty_runs"),
            Delivery.total_runs.label("total_runs"),
            Delivery.extra_type.label("extra_type"),
            Delivery.is_legal_ball.label("is_legal_ball"),
            Delivery.is_wicket.label("is_wicket"),
            Delivery.dismissal_kind.label("dismissal_kind"),
            Delivery.dismissed_player_id.label("dismissed_player_id"),
            DeliveryMatchState.current_score.label("current_score"),
            DeliveryMatchState.wickets_lost.label("wickets_lost"),
            DeliveryMatchState.balls_bowled.label("balls_bowled"),
            DeliveryMatchState.balls_remaining.label("balls_remaining"),
            DeliveryMatchState.wickets_remaining.label("wickets_remaining"),
            DeliveryMatchState.current_run_rate.label("current_run_rate"),
            DeliveryMatchState.required_run_rate.label("required_run_rate"),
            DeliveryMatchState.prev_over_runs.label("prev_over_runs"),
            DeliveryMatchState.prev_over_wickets.label("prev_over_wickets"),
            DeliveryMatchState.innings_phase.label("innings_phase"),
            DeliveryMatchState.win_probability_batting.label("win_probability_batting"),
            DeliveryMatchState.batter_pressure_score.label("batter_pressure_score"),
            DeliveryMatchState.bowler_pressure_score.label("bowler_pressure_score"),
            DeliveryMatchState.bps_components.label("bps_components"),
            DeliveryMatchState.wps_components.label("wps_components"),
            DeliveryMatchState.expected_runs.label("expected_runs"),
        )
        .join(Innings, Delivery.innings_id == Innings.id)
        .join(Match, Innings.match_id == Match.id)
        .join(Competition, Match.competition_id == Competition.id)
        .join(Season, Match.season_id == Season.id)
        .outerjoin(Venue, Match.venue_id == Venue.id)
        .outerjoin(DeliveryMatchState, DeliveryMatchState.delivery_id == Delivery.id)
    )
    if format_code and format_code.upper() != "ALL":
        stmt = stmt.where(Match.format_code == format_code.upper())

    result = await session.execute(stmt)
    rows = result.all()

    total_players = int((await session.execute(select(func.count(Player.id)))).scalar() or 0)
    verified_players = int(
        (
            await session.execute(
                select(func.count(Player.id)).where(Player.identity_status == "VERIFIED")
            )
        ).scalar()
        or 0
    )
    verified_pct = (verified_players * 100.0 / total_players) if total_players > 0 else 0.0

    if not rows:
        return pd.DataFrame(), verified_pct

    # Lookup batting hands, bowling types, and batting positions
    bat_hands = {
        str(pid): str(hand)
        for pid, hand in (
            await session.execute(
                select(PlayerBattingStyle.player_id, PlayerBattingStyle.batting_hand).where(
                    PlayerBattingStyle.is_primary.is_(True)
                )
            )
        ).all()
    }
    bowl_types = {
        str(pid): str(btype)
        for pid, btype in (
            await session.execute(
                select(PlayerBowlingStyle.player_id, PlayerBowlingStyle.bowling_type).where(
                    PlayerBowlingStyle.is_primary.is_(True)
                )
            )
        ).all()
    }
    bat_positions = {
        (str(mid), str(pid)): pos
        for mid, pid, pos in (
            await session.execute(
                select(
                    PlayerAppearance.match_id,
                    PlayerAppearance.player_id,
                    PlayerAppearance.batting_position,
                )
            )
        ).all()
        if pos is not None
    }

    records: list[dict[str, Any]] = []
    for r in rows:
        bps_c = r.bps_components or {}
        wps_c = r.wps_components or {}
        pid_bat = str(r.batter_id)
        pid_bowl = str(r.bowler_id)
        mid_s = str(r.match_id)
        records.append(
            {
                "delivery_id": str(r.delivery_id),
                "match_id": mid_s,
                "match_date": r.match_date,
                "season_label": r.season_label,
                "format_code": r.format_code,
                "competition_name": r.competition_name,
                "venue_name": r.venue_canonical or r.venue_fallback or "UNKNOWN",
                "innings_number": r.innings_number,
                "batting_team_id": str(r.batting_team_id),
                "bowling_team_id": str(r.bowling_team_id),
                "over_number": r.over_number,
                "ball_sequence": r.ball_sequence,
                "batter_id": pid_bat,
                "bowler_id": pid_bowl,
                "batting_position": bat_positions.get((mid_s, pid_bat)),
                "batter_hand": bat_hands.get(pid_bat, "UNKNOWN"),
                "bowler_type": bowl_types.get(pid_bowl, "UNKNOWN"),
                "batter_runs": r.batter_runs,
                "extra_runs": r.extra_runs,
                "penalty_runs": r.penalty_runs,
                "total_runs": r.total_runs,
                "extra_type": r.extra_type,
                "is_legal_ball": r.is_legal_ball,
                "is_wicket": r.is_wicket,
                "is_bowler_wicket": bool(r.is_wicket and is_bowler_credited_wicket(r.dismissal_kind)),
                "dismissal_kind": r.dismissal_kind,
                "dismissed_player_id": str(r.dismissed_player_id) if r.dismissed_player_id else None,
                "current_score": r.current_score if r.current_score is not None else 0,
                "wickets_lost": r.wickets_lost if r.wickets_lost is not None else 0,
                "balls_bowled": r.balls_bowled if r.balls_bowled is not None else 0,
                "balls_remaining": r.balls_remaining,
                "wickets_remaining": r.wickets_remaining if r.wickets_remaining is not None else 10,
                "current_run_rate": r.current_run_rate if r.current_run_rate is not None else 0.0,
                "required_run_rate": r.required_run_rate,
                "prev_over_runs": r.prev_over_runs if r.prev_over_runs is not None else 0,
                "prev_over_wickets": r.prev_over_wickets if r.prev_over_wickets is not None else 0,
                "innings_phase": r.innings_phase,
                "win_probability_batting": r.win_probability_batting,
                "batter_pressure_score": r.batter_pressure_score,
                "bowler_pressure_score": r.bowler_pressure_score,
                "bps_R": bps_c.get("R"),
                "bps_W": bps_c.get("W"),
                "bps_U": bps_c.get("U"),
                "bps_I": bps_c.get("I"),
                "bps_M": bps_c.get("M"),
                "wps_S": wps_c.get("S"),
                "wps_W": wps_c.get("W"),
                "wps_U": wps_c.get("U"),
                "wps_I": wps_c.get("I"),
                "wps_T": wps_c.get("T"),
                "expected_runs": r.expected_runs if r.expected_runs is not None else 1.35,
            }
        )

    return pd.DataFrame(records), verified_pct


async def audit_database_ml_readiness(
    session: AsyncSession, format_code: str | None = None
) -> dict[str, Any]:
    settings = get_settings()
    raw_df, verified_pct = await _load_delivery_ml_dataframe(session, format_code=format_code)
    return audit_delivery_dataset(
        raw_df=raw_df,
        verified_identity_pct=verified_pct,
        min_matches=settings.ml_min_matches,
        min_deliveries=settings.ml_min_deliveries,
        min_seasons=settings.ml_min_seasons,
    )


async def execute_ml_training_run(
    session: AsyncSession,
    format_code: str | None = None,
    version_tag: str = "5.0.0",
) -> MLTrainingRun:
    settings = get_settings()
    fmt_scope = (format_code or "ALL").upper()
    raw_df, verified_pct = await _load_delivery_ml_dataframe(session, format_code=format_code)
    run_code = f"run-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"

    result = run_training_pipeline(
        raw_df=raw_df,
        models_root=settings.ml_models_dir,
        run_code=run_code,
        version=f"{version_tag}-{uuid.uuid4().hex[:4]}",
        verified_identity_pct=verified_pct,
        min_matches=settings.ml_min_matches,
        min_deliveries=settings.ml_min_deliveries,
        min_seasons=settings.ml_min_seasons,
    )

    run_row = MLTrainingRun(
        run_code=result["run_code"],
        data_origin="REAL_DB",
        pipeline_status=result["pipeline_status"],
        feature_version=result["feature_version"],
        format_scope=fmt_scope,
        data_audit=result["data_audit"],
        split_summary=result["split_summary"],
        notes=result["notes"],
        started_at=result["started_at"],
        completed_at=result["completed_at"],
    )
    session.add(run_row)
    await session.flush()

    data_ref = f"REAL_DB:{fmt_scope}:{result['data_audit']['total_matches']}m/{result['data_audit']['total_deliveries']}d"
    for cand in result["candidates"]:
        session.add(
            MLModelRegistry(
                model_name=cand.model_name,
                task_domain=cand.task_domain,
                task_name=cand.task_name,
                algorithm=cand.algorithm,
                model_version=cand.model_version,
                feature_version=result["feature_version"],
                training_run_id=run_row.id,
                training_data_reference=data_ref,
                trained_at=result["completed_at"],
                artifact_path=cand.artifact_path,
                artifact_sha256=cand.artifact_sha256,
                metrics=cand.metrics,
                baseline_metrics=cand.baseline_metrics,
                unseen_player_metrics=cand.unseen_player_metrics,
                feature_importance=cand.feature_importance,
                is_selected=cand.is_selected,
                model_status=cand.model_status,
                approval_status="PENDING_REVIEW" if cand.model_status == "VALIDATED" else "REJECTED",
                rejection_reason=cand.rejection_reason,
            )
        )

    for assign in result["archetype_assignments"]:
        session.add(
            PlayerArchetype(
                player_id=uuid.UUID(assign["player_id"]),
                format_code=fmt_scope,
                discipline=assign["discipline"],
                training_run_id=run_row.id,
                cluster_id=assign["cluster_id"],
                archetype_label=assign["archetype_label"],
                silhouette_contribution=assign["silhouette_contribution"],
                feature_vector=assign["feature_vector"],
                neighbors=assign["neighbors"],
                is_anomaly=assign["is_anomaly"],
                anomaly_score=assign["anomaly_score"],
                anomaly_reasons=assign["anomaly_reasons"],
            )
        )

    await session.commit()
    await session.refresh(run_row)
    return run_row


async def review_registered_model(
    session: AsyncSession,
    model_id: uuid.UUID,
    action: str,
    reason: str | None = None,
) -> MLModelRegistry:
    model = (
        await session.execute(select(MLModelRegistry).where(MLModelRegistry.id == model_id))
    ).scalar_one_or_none()
    if model is None:
        raise AppError("Model registry entry not found.", code="MODEL_NOT_FOUND", status_code=404)

    if action == "APPROVE":
        if model.model_status != "VALIDATED":
            raise AppError(
                "Only VALIDATED models that beat baseline can be approved for production.",
                code="MODEL_NOT_VALIDATED",
                status_code=400,
            )
        # Archive previous approved model for same task (explicit human replacement only)
        prev_approved = (
            await session.execute(
                select(MLModelRegistry).where(
                    MLModelRegistry.task_name == model.task_name,
                    MLModelRegistry.approval_status == "APPROVED",
                    MLModelRegistry.id != model.id,
                )
            )
        ).scalars().all()
        for prev in prev_approved:
            prev.approval_status = "ARCHIVED"
            prev.model_status = "ARCHIVED"
        model.approval_status = "APPROVED"
        model.rejection_reason = None
    else:
        model.approval_status = "REJECTED"
        model.model_status = "REJECTED"
        model.is_selected = False
        model.rejection_reason = reason or "Rejected during human model review."

    await session.commit()
    await session.refresh(model)
    return model


async def compute_and_store_reliability(
    session: AsyncSession, format_code: str = "ALL"
) -> dict[str, Any]:
    fmt = format_code.upper()
    raw_df, _ = await _load_delivery_ml_dataframe(session, format_code=None if fmt == "ALL" else fmt)
    bat_profiles = compute_player_reliability_profiles(raw_df, format_code=fmt, discipline="BATTING")
    bowl_profiles = compute_player_reliability_profiles(raw_df, format_code=fmt, discipline="BOWLING")

    all_profiles = bat_profiles + bowl_profiles
    now = datetime.now(timezone.utc)
    if all_profiles:
        values = [
            {
                "id": uuid.uuid4(),
                "created_at": now,
                "updated_at": now,
                "player_id": uuid.UUID(p["player_id"]),
                "format_code": p["format_code"],
                "discipline": p["discipline"],
                "calculation_version": p["calculation_version"],
                "performance_quality_score": p["performance_quality_score"],
                "reliability_score": p["reliability_score"],
                "evidence_confidence_score": p["evidence_confidence_score"],
                "raw_score": p["raw_score"],
                "baseline_score": p["baseline_score"],
                "adjusted_score": p["adjusted_score"],
                "sample_size_n": p["sample_size_n"],
                "matches_count": p["matches_count"],
                "high_pressure_balls": p["high_pressure_balls"],
                "shrinkage_k": p["shrinkage_k"],
                "shrinkage_method": p["shrinkage_method"],
                "ci_lower": p["ci_lower"],
                "ci_upper": p["ci_upper"],
                "variance_metric": p["variance_metric"],
                "recent_form_score": p["recent_form_score"],
                "data_coverage_pct": p["data_coverage_pct"],
                "prediction_uncertainty": p["prediction_uncertainty"],
                "details": p["details"],
            }
            for p in all_profiles
        ]
        stmt = pg_insert(PlayerReliabilityProfile).values(values)
        update_cols = {
            c: stmt.excluded[c]
            for c in values[0].keys()
            if c not in {"id", "created_at", "player_id", "format_code", "discipline", "calculation_version"}
        }
        await session.execute(
            stmt.on_conflict_do_update(
                constraint="uq_player_rel_fmt_disc_ver",
                set_=update_cols,
            )
        )
        await session.commit()

    return {
        "format_code": fmt,
        "batting_profiles_computed": len(bat_profiles),
        "bowling_profiles_computed": len(bowl_profiles),
        "calculation_version": RELIABILITY_VERSION,
    }


async def get_player_reliability_summary(
    session: AsyncSession, player_id: uuid.UUID, format_code: str = "ALL"
) -> dict[str, Any]:
    player = (await session.execute(select(Player).where(Player.id == player_id))).scalar_one_or_none()
    if player is None:
        raise AppError("Player not found.", code="PLAYER_NOT_FOUND", status_code=404)

    fmt = format_code.upper()
    rows = (
        await session.execute(
            select(PlayerReliabilityProfile).where(
                PlayerReliabilityProfile.player_id == player_id,
                PlayerReliabilityProfile.format_code == fmt,
            )
        )
    ).scalars().all()
    by_disc = {r.discipline: r for r in rows}
    return {
        "player_id": player.id,
        "canonical_name": player.canonical_name,
        "format_code": fmt,
        "batting": by_disc.get("BATTING"),
        "bowling": by_disc.get("BOWLING"),
    }


async def predict_delivery_from_registry(
    session: AsyncSession, features_dict: dict[str, Any]
) -> dict[str, Any]:
    """Load APPROVED/VALIDATED models for prediction; transparently fall back to Phase 4 baseline if none exist."""
    approved_models = (
        await session.execute(
            select(MLModelRegistry).where(
                MLModelRegistry.approval_status == "APPROVED",
                MLModelRegistry.task_domain.in_(["BATTING", "BOWLING"]),
                MLModelRegistry.artifact_path.is_not(None),
            )
        )
    ).scalars().all()

    if not approved_models:
        # Honest fallback: Phase 4 non-ML heuristic baseline explicitly tagged
        st = PreDeliveryState(
            delivery_id="api_preview",
            innings_number=int(features_dict["innings_number"]),
            format_code=str(features_dict["format_code"]).upper(),
            over_number=int(features_dict["over_number"]),
            ball_sequence=int(features_dict["ball_sequence"]),
            current_score=int(features_dict["current_score"]),
            wickets_lost=int(features_dict["wickets_lost"]),
            balls_bowled=int(features_dict["balls_bowled"]),
            balls_remaining=int(features_dict["balls_remaining"]),
            wickets_remaining=int(features_dict["wickets_remaining"]),
            scheduled_balls=int(features_dict["balls_bowled"]) + int(features_dict["balls_remaining"]),
            target_runs=None,
            runs_required=None,
            current_run_rate=float(features_dict["current_run_rate"]),
            required_run_rate=features_dict.get("required_run_rate"),
            expected_par_score=None,
            innings_phase=str(features_dict["innings_phase"]).upper(),
            prev_over_runs=int(features_dict["prev_over_runs"]),
            prev_over_wickets=int(features_dict["prev_over_wickets"]),
            match_state_label="PREVIEW",
        )
        exp_r, exp_w = _baseline_expected_outcomes(st)
        return {
            "model_available": False,
            "status": "AWAITING_DATA",
            "prediction_source": "PHASE4_BASELINE_NOT_ML",
            "predictions": {
                "baseline_expected_runs": exp_r,
                "baseline_expected_wicket_prob": exp_w,
            },
            "notes": (
                "No APPROVED ML model is registered yet (awaiting sufficient validated real data and human model review). "
                "Returned values are Phase 4 non-ML contextual baselines only."
            ),
        }

    row_df = pd.DataFrame([features_dict])
    row_df["batter_is_unseen"] = 1.0 if features_dict.get("batter_prior_balls") in (None, 0) else 0.0
    row_df["bowler_is_unseen"] = 1.0 if features_dict.get("bowler_prior_legal_balls") in (None, 0) else 0.0
    row_df["is_high_pressure_bps"] = 1.0 if float(features_dict.get("batter_pressure_score", 0)) >= 50.0 else 0.0
    row_df["is_high_pressure_wps"] = 1.0 if float(features_dict.get("bowler_pressure_score", 0)) >= 50.0 else 0.0

    preds: dict[str, Any] = {}
    for m in approved_models:
        pipe = load_model_artifact(m.artifact_path, m.artifact_sha256)
        if hasattr(pipe, "predict_proba"):
            val = float(pipe.predict_proba(row_df)[0, 1])
        else:
            val = float(pipe.predict(row_df)[0])
        preds[m.task_name] = {
            "value": round(val, 4),
            "model_name": m.model_name,
            "model_version": m.model_version,
            "algorithm": m.algorithm,
        }

    return {
        "model_available": True,
        "status": "PREDICTED",
        "prediction_source": "APPROVED_ML_REGISTRY",
        "predictions": preds,
        "notes": "Predictions generated using approved registry models; unseen players receive imputed priors.",
    }


async def compare_players_side_by_side(
    session: AsyncSession, player_ids: list[uuid.UUID], format_code: str = "ALL"
) -> dict[str, Any]:
    if len(player_ids) < 2 or len(player_ids) > 3:
        raise AppError(
            "Select between 2 and 3 players for comparison.",
            code="INVALID_COMPARISON_COUNT",
            status_code=400,
        )

    fmt_filter = None if format_code.upper() == "ALL" else format_code.upper()
    fmt_key = format_code.upper()
    items: list[dict[str, Any]] = []
    bat_balls_list: list[tuple[str, int]] = []
    bowl_balls_list: list[tuple[str, int]] = []

    for pid in player_ids:
        intel = await get_player_intelligence_analytics(session, player_id=pid, format_code=fmt_filter)
        rel = await get_player_reliability_summary(session, player_id=pid, format_code=fmt_key)
        archs = (
            await session.execute(
                select(PlayerArchetype)
                .where(PlayerArchetype.player_id == pid)
                .order_by(PlayerArchetype.created_at.desc())
                .limit(2)
            )
        ).scalars().all()
        bat_overall = intel["batting"]["overall"]
        bowl_overall = intel["bowling"]["overall"]
        bat_balls_list.append((intel["player"]["canonical_name"], int(bat_overall.get("balls_faced", 0))))
        bowl_balls_list.append((intel["player"]["canonical_name"], int(bowl_overall.get("legal_balls", 0))))
        items.append(
            {
                "player_id": pid,
                "canonical_name": intel["player"]["canonical_name"],
                "country": intel["player"]["country"],
                "primary_role": intel["player"]["primary_role"],
                "identity_status": intel["player"]["identity_status"],
                "batting_overall": bat_overall,
                "bowling_overall": bowl_overall,
                "batting_high_pressure": intel["batting"]["by_pressure_tier"].get("HIGH_OR_CRITICAL"),
                "bowling_high_pressure": intel["bowling"]["by_pressure_tier"].get("HIGH_OR_CRITICAL"),
                "batting_reliability": rel["batting"],
                "bowling_reliability": rel["bowling"],
                "archetypes": [
                    {
                        "discipline": a.discipline,
                        "archetype_label": a.archetype_label,
                        "is_anomaly": a.is_anomaly,
                    }
                    for a in archs
                ],
            }
        )

    warnings: list[str] = []
    bat_counts = [b for _, b in bat_balls_list if b > 0]
    if len(bat_counts) >= 2 and max(bat_counts) >= 3 * min(bat_counts):
        warnings.append(
            "Significant batting sample-size disparity detected ("
            + ", ".join(f"{n}: {b} balls" for n, b in bat_balls_list)
            + "). Prioritize Empirical Bayes adjusted scores and confidence intervals over raw averages."
        )
    bowl_counts = [b for _, b in bowl_balls_list if b > 0]
    if len(bowl_counts) >= 2 and max(bowl_counts) >= 3 * min(bowl_counts):
        warnings.append(
            "Significant bowling sample-size disparity detected ("
            + ", ".join(f"{n}: {b} balls" for n, b in bowl_balls_list)
            + "). Prioritize Empirical Bayes adjusted scores and confidence intervals."
        )

    return {
        "format_code": fmt_key,
        "players": items,
        "sample_size_warnings": warnings,
    }
