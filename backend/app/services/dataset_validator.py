"""Comprehensive dataset validation, quarantine isolation, and reconciliation."""

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Match, Player, Team
from app.schemas.ingestion import QualityReportSummary
from app.services.schema_registry import DATASET_SPECS


@dataclass
class IssueDraft:
    row_number: int | None
    severity: str  # ERROR | WARNING | QUARANTINE | DUPLICATE | RECONCILIATION
    rule_code: str
    field_name: str | None
    message: str
    raw_record: dict[str, Any] | None = None


@dataclass
class ValidationOutcome:
    status: str
    quality: QualityReportSummary
    valid_df: pd.DataFrame
    issues: list[IssueDraft] = field(default_factory=list)
    error_summary: str | None = None


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and pd.isna(val):
        return True
    if isinstance(val, str) and val.strip() == "":
        return True
    return False


def _to_int(val: Any) -> int | None:
    if _is_missing(val):
        return None
    if isinstance(val, bool):
        return int(val)
    try:
        f = float(str(val).strip())
        if not f.is_integer():
            return None
        return int(f)
    except (ValueError, TypeError):
        return None


def _to_float(val: Any) -> float | None:
    if _is_missing(val):
        return None
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return None


def _to_bool(val: Any) -> bool | None:
    if _is_missing(val):
        return None
    if isinstance(val, bool):
        return val
    text = str(val).strip().lower()
    if text in {"1", "true", "yes", "y"}:
        return True
    if text in {"0", "false", "no", "n"}:
        return False
    return None


def _to_date(val: Any) -> date | None:
    if _is_missing(val):
        return None
    try:
        parsed = pd.to_datetime(val, errors="raise")
        d = parsed.date()
        # Reject impossible pre-Test-cricket or far-future dates.
        if d < date(1877, 1, 1) or d > date.today() + timedelta(days=365):
            return None
        return d
    except Exception:
        return None


def _clean_raw_dict(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in row.items():
        if _is_missing(v):
            out[str(k)] = None
        elif hasattr(v, "isoformat"):
            out[str(k)] = v.isoformat()
        elif isinstance(v, (int, float, bool, str)):
            out[str(k)] = v
        else:
            out[str(k)] = str(v)
    return out


def _apply_column_mapping(df: pd.DataFrame, column_mapping: dict[str, str]) -> pd.DataFrame:
    """Rename mapped source columns to canonical names without modifying non-mapped names."""
    rename_map = {src: dst for src, dst in column_mapping.items() if src in df.columns and dst}
    mapped = df.rename(columns=rename_map).copy()
    # Keep only first occurrence if duplicate canonical targets somehow arise.
    mapped = mapped.loc[:, ~mapped.columns.duplicated()]
    return mapped


async def validate_dataset(
    session: AsyncSession,
    raw_df: pd.DataFrame,
    dataset_type: str | None,
    column_mapping: dict[str, str],
    requires_manual_mapping: bool = False,
) -> ValidationOutcome:
    """Validate mapped dataset rows, isolate invalid records, and compute quality report."""
    total_rows = len(raw_df)
    if not dataset_type or dataset_type not in DATASET_SPECS:
        return ValidationOutcome(
            status="AWAITING_MAPPING",
            quality=QualityReportSummary(total_rows=total_rows),
            valid_df=pd.DataFrame(),
            issues=[
                IssueDraft(
                    row_number=None,
                    severity="WARNING",
                    rule_code="DATASET_TYPE_UNCERTAIN",
                    field_name=None,
                    message="Dataset type could not be determined automatically. Select a dataset type and map columns.",
                )
            ],
            error_summary="Dataset type requires manual selection.",
        )

    spec = DATASET_SPECS[dataset_type]
    df = _apply_column_mapping(raw_df, column_mapping)
    missing_cols = [col for col in spec.required_fields if col not in df.columns]

    if missing_cols:
        issues = [
            IssueDraft(
                row_number=None,
                severity="ERROR",
                rule_code="MISSING_REQUIRED_COLUMN",
                field_name=col,
                message=f"Required canonical column '{col}' is not mapped.",
            )
            for col in missing_cols
        ]
        status = "AWAITING_MAPPING" if requires_manual_mapping or len(column_mapping) > 0 else "REJECTED"
        return ValidationOutcome(
            status=status,
            quality=QualityReportSummary(
                total_rows=total_rows,
                missing_fields_count=len(missing_cols),
            ),
            valid_df=pd.DataFrame(),
            issues=issues,
            error_summary=f"Missing required columns: {', '.join(missing_cols)}",
        )

    # Preload known canonical entities from PostgreSQL for reference/unmatched reporting.
    existing_players = {
        name.strip().lower()
        for (name,) in (await session.execute(select(Player.canonical_name))).all()
        if name
    }
    existing_teams = {
        name.strip().lower()
        for (name,) in (await session.execute(select(Team.canonical_name))).all()
        if name
    }
    existing_match_keys = {
        key.strip()
        for (key,) in (
            await session.execute(
                select(Match.source_match_key).where(Match.source_match_key.is_not(None))
            )
        ).all()
        if key
    }

    issues: list[IssueDraft] = []
    valid_records: list[dict[str, Any]] = []
    seen_keys: set[tuple[Any, ...]] = set()

    unmatched_players_set: set[str] = set()
    unmatched_teams_set: set[str] = set()
    missing_matches_set: set[str] = set()
    duplicate_count = 0
    quarantined_count = 0
    warning_count = 0
    missing_fields_count = 0
    reconciliation_count = 0

    for idx, row_series in df.iterrows():
        row_num = int(idx) + 1
        row = row_series.to_dict()
        raw_clean = _clean_raw_dict(row)
        row_errors: list[IssueDraft] = []
        row_warnings: list[IssueDraft] = []

        # 1. Required fields non-null check
        for req_col in spec.required_fields:
            if _is_missing(row.get(req_col)):
                missing_fields_count += 1
                row_errors.append(
                    IssueDraft(
                        row_number=row_num,
                        severity="QUARANTINE",
                        rule_code="MISSING_REQUIRED_VALUE",
                        field_name=req_col,
                        message=f"Required field '{req_col}' is empty.",
                        raw_record=raw_clean,
                    )
                )

        # 2. Dataset-specific type, domain, and consistency checks
        normalized: dict[str, Any] = dict(raw_clean)

        if dataset_type == "ball_by_ball":
            inn = _to_int(row.get("innings_number"))
            over = _to_int(row.get("over_number"))
            ball = _to_int(row.get("ball_sequence"))
            b_runs = _to_int(row.get("batter_runs"))
            e_runs = _to_int(row.get("extra_runs"))
            p_runs = _to_int(row.get("penalty_runs")) or 0
            t_runs = _to_int(row.get("total_runs"))

            if inn is None or inn < 1 or inn > 4:
                row_errors.append(
                    IssueDraft(row_num, "QUARANTINE", "INVALID_INNINGS_NUMBER", "innings_number", f"Invalid innings number: {row.get('innings_number')}", raw_clean)
                )
            if over is None or over < 0:
                row_errors.append(
                    IssueDraft(row_num, "QUARANTINE", "INVALID_OVER_NUMBER", "over_number", f"Invalid over number: {row.get('over_number')}", raw_clean)
                )
            if ball is None or ball < 1:
                row_errors.append(
                    IssueDraft(row_num, "QUARANTINE", "INVALID_BALL_SEQUENCE", "ball_sequence", f"Invalid ball sequence: {row.get('ball_sequence')}", raw_clean)
                )
            for field_name, val in (("batter_runs", b_runs), ("extra_runs", e_runs), ("penalty_runs", p_runs), ("total_runs", t_runs)):
                if val is None or val < 0:
                    row_errors.append(
                        IssueDraft(row_num, "QUARANTINE", "NEGATIVE_OR_INVALID_RUNS", field_name, f"Invalid runs value in '{field_name}': {row.get(field_name)}", raw_clean)
                    )
            if b_runs is not None and e_runs is not None and t_runs is not None and (b_runs + e_runs + p_runs != t_runs):
                row_errors.append(
                    IssueDraft(
                        row_num,
                        "QUARANTINE",
                        "RUN_TOTAL_MISMATCH",
                        "total_runs",
                        f"batter_runs ({b_runs}) + extra_runs ({e_runs}) + penalty_runs ({p_runs}) != total_runs ({t_runs}).",
                        raw_clean,
                    )
                )

            extra_type = str(row.get("extra_type") or "").strip().lower() or None
            is_legal = extra_type not in {"wide", "wides", "wd", "noball", "no-ball", "nb"}
            is_wicket = _to_bool(row.get("is_wicket"))
            if is_wicket is None:
                is_wicket = not _is_missing(row.get("dismissal_kind"))
            dismissal_kind = str(row.get("dismissal_kind") or "").strip().lower() or None
            if is_wicket and not dismissal_kind:
                row_warnings.append(
                    IssueDraft(row_num, "WARNING", "MISSING_DISMISSAL_KIND", "dismissal_kind", "Wicket flagged without dismissal_kind.", raw_clean)
                )
            if dismissal_kind == "run out" and is_wicket:
                # Track cleanly so Phase 3 never credits bowler with run-out wickets.
                row_warnings.append(
                    IssueDraft(row_num, "WARNING", "NON_BOWLER_WICKET_NOTED", "dismissal_kind", "Run-out wicket recorded; bowler credit excluded.", raw_clean)
                )

            if not _is_missing(row.get("match_date")) and _to_date(row.get("match_date")) is None:
                row_errors.append(
                    IssueDraft(row_num, "QUARANTINE", "INVALID_DATE", "match_date", f"Invalid match_date: {row.get('match_date')}", raw_clean)
                )

            mk = str(row.get("match_key") or "").strip()
            if mk and mk not in existing_match_keys:
                missing_matches_set.add(mk)
            for p_col in ("batter_name", "bowler_name"):
                p_val = str(row.get(p_col) or "").strip()
                if p_val and p_val.lower() not in existing_players:
                    unmatched_players_set.add(p_val)
            for t_col in ("batting_team", "bowling_team"):
                t_val = str(row.get(t_col) or "").strip()
                if t_val and t_val.lower() not in existing_teams:
                    unmatched_teams_set.add(t_val)

            dedup_key = (mk, inn, over, ball)
            normalized.update(
                {
                    "match_key": mk,
                    "innings_number": inn,
                    "over_number": over,
                    "ball_sequence": ball,
                    "batter_runs": b_runs,
                    "extra_runs": e_runs,
                    "penalty_runs": p_runs,
                    "total_runs": t_runs,
                    "extra_type": extra_type,
                    "is_legal_ball": is_legal,
                    "is_wicket": bool(is_wicket),
                    "dismissal_kind": dismissal_kind,
                }
            )

        elif dataset_type == "matches":
            m_date = _to_date(row.get("match_date"))
            if m_date is None:
                row_errors.append(
                    IssueDraft(row_num, "QUARANTINE", "INVALID_DATE", "match_date", f"Invalid match date: {row.get('match_date')}", raw_clean)
                )
            sched_balls = _to_int(row.get("scheduled_legal_balls"))
            if not _is_missing(row.get("scheduled_legal_balls")) and (sched_balls is None or sched_balls <= 0):
                row_errors.append(
                    IssueDraft(row_num, "QUARANTINE", "INVALID_SCHEDULED_BALLS", "scheduled_legal_balls", "scheduled_legal_balls must be a positive integer.", raw_clean)
                )
            for t_col in ("team1_name", "team2_name"):
                t_val = str(row.get(t_col) or "").strip()
                if t_val and t_val.lower() not in existing_teams:
                    unmatched_teams_set.add(t_val)
            mk = str(row.get("match_key") or "").strip()
            dedup_key = (mk,)
            normalized.update(
                {
                    "match_key": mk,
                    "match_date": m_date.isoformat() if m_date else None,
                    "scheduled_legal_balls": sched_balls,
                    "is_dls_revised": bool(_to_bool(row.get("is_dls_revised")) or False),
                }
            )

        elif dataset_type == "players":
            dob = _to_date(row.get("date_of_birth"))
            if not _is_missing(row.get("date_of_birth")) and dob is None:
                row_errors.append(
                    IssueDraft(row_num, "QUARANTINE", "INVALID_DATE", "date_of_birth", f"Invalid date_of_birth: {row.get('date_of_birth')}", raw_clean)
                )
            c_name = str(row.get("canonical_name") or "").strip()
            dedup_key = (c_name.lower(), str(row.get("external_player_id") or "").strip())
            normalized.update(
                {
                    "canonical_name": c_name,
                    "date_of_birth": dob.isoformat() if dob else None,
                    "is_wicketkeeper": bool(_to_bool(row.get("is_wicketkeeper")) or False),
                }
            )

        elif dataset_type == "teams":
            c_name = str(row.get("canonical_name") or "").strip()
            dedup_key = (c_name.lower(),)
            normalized["canonical_name"] = c_name

        elif dataset_type == "competitions":
            c_name = str(row.get("name") or "").strip()
            dedup_key = (c_name.lower(),)
            normalized["name"] = c_name

        elif dataset_type == "innings":
            inn = _to_int(row.get("innings_number"))
            inn_total = _to_int(row.get("innings_total"))
            wkts = _to_int(row.get("wickets_lost"))
            l_balls = _to_int(row.get("legal_balls"))
            if inn is None or inn < 1 or inn > 4:
                row_errors.append(IssueDraft(row_num, "QUARANTINE", "INVALID_INNINGS_NUMBER", "innings_number", "Innings number must be 1..4.", raw_clean))
            if inn_total is None or inn_total < 0:
                row_errors.append(IssueDraft(row_num, "QUARANTINE", "NEGATIVE_OR_INVALID_RUNS", "innings_total", "Innings total must be >= 0.", raw_clean))
            if wkts is None or wkts < 0 or wkts > 10:
                row_errors.append(IssueDraft(row_num, "QUARANTINE", "INVALID_WICKETS", "wickets_lost", "Wickets lost must be 0..10.", raw_clean))
            if l_balls is None or l_balls < 0:
                row_errors.append(IssueDraft(row_num, "QUARANTINE", "INVALID_LEGAL_BALLS", "legal_balls", "legal_balls must be >= 0.", raw_clean))
            mk = str(row.get("match_key") or "").strip()
            if mk and mk not in existing_match_keys:
                missing_matches_set.add(mk)
            dedup_key = (mk, inn)
            normalized.update(
                {
                    "match_key": mk,
                    "innings_number": inn,
                    "innings_total": inn_total,
                    "wickets_lost": wkts,
                    "legal_balls": l_balls,
                    "target_runs": _to_int(row.get("target_runs")),
                }
            )

        elif dataset_type == "playing_xi":
            mk = str(row.get("match_key") or "").strip()
            p_name = str(row.get("player_name") or "").strip()
            t_name = str(row.get("team_name") or "").strip()
            if mk and mk not in existing_match_keys:
                missing_matches_set.add(mk)
            if p_name and p_name.lower() not in existing_players:
                unmatched_players_set.add(p_name)
            if t_name and t_name.lower() not in existing_teams:
                unmatched_teams_set.add(t_name)
            dedup_key = (mk, p_name.lower())
            normalized.update(
                {
                    "match_key": mk,
                    "is_captain": bool(_to_bool(row.get("is_captain")) or False),
                    "is_wicketkeeper": bool(_to_bool(row.get("is_wicketkeeper")) or False),
                }
            )

        elif dataset_type == "scorecards":
            inn = _to_int(row.get("innings_number"))
            runs = _to_int(row.get("runs"))
            balls = _to_int(row.get("balls"))
            wkts = _to_int(row.get("wickets")) or 0
            disc = str(row.get("discipline") or "").strip().upper()
            if inn is None or inn < 1 or inn > 4:
                row_errors.append(IssueDraft(row_num, "QUARANTINE", "INVALID_INNINGS_NUMBER", "innings_number", "Invalid innings number.", raw_clean))
            if runs is None or runs < 0 or balls is None or balls < 0 or wkts < 0 or wkts > 10:
                row_errors.append(IssueDraft(row_num, "QUARANTINE", "INVALID_SCORECARD_VALUES", "runs", "Scorecard runs/balls/wickets cannot be negative.", raw_clean))
            if disc not in {"BATTING", "BOWLING"}:
                row_errors.append(IssueDraft(row_num, "QUARANTINE", "INVALID_DISCIPLINE", "discipline", "Discipline must be BATTING or BOWLING.", raw_clean))
            mk = str(row.get("match_key") or "").strip()
            p_name = str(row.get("player_name") or "").strip()
            if mk and mk not in existing_match_keys:
                missing_matches_set.add(mk)
            if p_name and p_name.lower() not in existing_players:
                unmatched_players_set.add(p_name)
            dedup_key = (mk, inn, p_name.lower(), disc)
            normalized.update(
                {
                    "match_key": mk,
                    "innings_number": inn,
                    "discipline": disc,
                    "runs": runs,
                    "balls": balls,
                    "wickets": wkts,
                    "innings_total": _to_int(row.get("innings_total")),
                }
            )

        elif dataset_type == "player_statistics":
            mp = _to_int(row.get("matches_played"))
            runs = _to_int(row.get("runs_scored")) or 0
            wkts = _to_int(row.get("wickets_taken")) or 0
            if mp is None or mp < 0 or runs < 0 or wkts < 0:
                row_errors.append(IssueDraft(row_num, "QUARANTINE", "NEGATIVE_STAT_VALUE", "matches_played", "Statistics counts must be non-negative integers.", raw_clean))
            p_name = str(row.get("player_name") or "").strip()
            if p_name and p_name.lower() not in existing_players:
                unmatched_players_set.add(p_name)
            dedup_key = (
                p_name.lower(),
                str(row.get("format_code") or "").strip().upper(),
                str(row.get("competition_name") or "").strip().lower(),
                str(row.get("season_label") or "").strip(),
            )
            normalized.update(
                {
                    "matches_played": mp,
                    "runs_scored": runs,
                    "wickets_taken": wkts,
                    "batting_average": _to_float(row.get("batting_average")),
                    "strike_rate": _to_float(row.get("strike_rate")),
                    "economy_rate": _to_float(row.get("economy_rate")),
                }
            )

        elif dataset_type == "auction_lists":
            bp = _to_float(row.get("base_price"))
            if bp is None or bp < 0:
                row_errors.append(IssueDraft(row_num, "QUARANTINE", "INVALID_BASE_PRICE", "base_price", "Base price must be a non-negative number.", raw_clean))
            p_name = str(row.get("player_name") or "").strip()
            if p_name and p_name.lower() not in existing_players:
                unmatched_players_set.add(p_name)
            dedup_key = (
                str(row.get("competition_name") or "").strip().lower(),
                str(row.get("season_label") or "").strip(),
                p_name.lower(),
            )
            normalized.update(
                {
                    "base_price": bp,
                    "is_overseas": bool(_to_bool(row.get("is_overseas")) or False),
                }
            )
        else:
            dedup_key = (row_num,)

        # 3. Duplicate record detection within file
        if dedup_key in seen_keys:
            duplicate_count += 1
            row_errors.append(
                IssueDraft(
                    row_number=row_num,
                    severity="DUPLICATE",
                    rule_code="DUPLICATE_RECORD",
                    field_name=None,
                    message=f"Duplicate key {dedup_key} detected within dataset.",
                    raw_record=raw_clean,
                )
            )
        else:
            seen_keys.add(dedup_key)

        if row_errors:
            quarantined_count += 1
            issues.extend(row_errors)
            continue

        if row_warnings:
            warning_count += 1
            issues.extend(row_warnings)

        valid_records.append(normalized)

    valid_df = pd.DataFrame(valid_records)

    # 4. Scorecard & Delivery Reconciliation Checks (when innings_total is available)
    if not valid_df.empty and dataset_type == "ball_by_ball" and "innings_total" in valid_df.columns:
        reconcile_df = valid_df.dropna(subset=["innings_total"])
        if not reconcile_df.empty:
            grouped = reconcile_df.groupby(["match_key", "innings_number"], dropna=False)
            for (mk, inn_num), grp in grouped:
                sum_runs = int(grp["total_runs"].sum())
                declared_vals = grp["innings_total"].dropna().unique().tolist()
                if declared_vals:
                    declared = int(float(declared_vals[0]))
                    if sum_runs != declared:
                        reconciliation_count += 1
                        issues.append(
                            IssueDraft(
                                row_number=None,
                                severity="RECONCILIATION",
                                rule_code="INNINGS_TOTAL_RECONCILIATION_MISMATCH",
                                field_name="innings_total",
                                message=f"Match {mk} innings {inn_num}: sum of delivery runs ({sum_runs}) != declared innings_total ({declared}).",
                            )
                        )

    if not valid_df.empty and dataset_type == "scorecards" and "innings_total" in valid_df.columns:
        bat_df = valid_df[valid_df["discipline"] == "BATTING"].dropna(subset=["innings_total"])
        if not bat_df.empty:
            for (mk, inn_num), grp in bat_df.groupby(["match_key", "innings_number"]):
                sum_bat = int(grp["runs"].sum())
                declared = int(float(grp["innings_total"].iloc[0]))
                if sum_bat > declared:
                    reconciliation_count += 1
                    issues.append(
                        IssueDraft(
                            row_number=None,
                            severity="RECONCILIATION",
                            rule_code="SCORECARD_EXCEEDS_INNINGS_TOTAL",
                            field_name="innings_total",
                            message=f"Match {mk} innings {inn_num}: batter scorecard runs ({sum_bat}) > declared innings_total ({declared}).",
                        )
                    )

    accepted_rows = len(valid_df)
    if accepted_rows == 0 and quarantined_count > 0:
        status = "QUARANTINED"
    elif accepted_rows > 0 and quarantined_count > 0:
        status = "PARTIAL"
    elif accepted_rows > 0 and (warning_count > 0 or reconciliation_count > 0):
        status = "VALID_WITH_WARNINGS"
    elif accepted_rows > 0:
        status = "VALIDATED"
    else:
        status = "REJECTED"

    quality = QualityReportSummary(
        total_rows=total_rows,
        accepted_rows=accepted_rows,
        warning_rows=warning_count,
        rejected_rows=0 if status != "REJECTED" else total_rows,
        quarantined_rows=quarantined_count,
        duplicate_rows=duplicate_count,
        missing_fields_count=missing_fields_count,
        unmatched_players=len(unmatched_players_set),
        unmatched_teams=len(unmatched_teams_set),
        missing_match_records=len(missing_matches_set),
        reconciliation_issues=reconciliation_count,
    )

    summary = (
        f"{accepted_rows}/{total_rows} rows valid; {quarantined_count} quarantined, "
        f"{duplicate_count} duplicates, {reconciliation_count} reconciliation issue(s)."
    )
    return ValidationOutcome(
        status=status,
        quality=quality,
        valid_df=valid_df,
        issues=issues,
        error_summary=summary if (quarantined_count or warning_count or reconciliation_count) else None,
    )


def write_staging_and_quarantine(
    staging_dir: Path,
    quarantine_dir: Path,
    job_id: str,
    valid_df: pd.DataFrame,
    issues: list[IssueDraft],
) -> tuple[str | None, str | None]:
    """Persist validated staged rows to Parquet and full issue logs to quarantine JSON."""
    staging_dir.mkdir(parents=True, exist_ok=True)
    quarantine_dir.mkdir(parents=True, exist_ok=True)

    staging_uri: str | None = None
    if not valid_df.empty:
        staging_path = staging_dir / f"{job_id}.parquet"
        valid_df.to_parquet(staging_path, index=False)
        staging_uri = str(staging_path)

    quarantine_uri: str | None = None
    if issues:
        q_path = quarantine_dir / f"{job_id}_issues.json"
        payload = [
            {
                "row_number": item.row_number,
                "severity": item.severity,
                "rule_code": item.rule_code,
                "field_name": item.field_name,
                "message": item.message,
                "raw_record": item.raw_record,
            }
            for item in issues
        ]
        q_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        quarantine_uri = str(q_path)

    return staging_uri, quarantine_uri
