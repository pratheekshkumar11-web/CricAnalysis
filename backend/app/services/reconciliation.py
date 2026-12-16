"""Canonical match, innings, delivery, dismissal, and scorecard reconciliation service."""

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models import (
    Delivery,
    Dismissal,
    Innings,
    Match,
    MatchTeam,
    PlayerAppearance,
    PlayerMatchStats,
    Scorecard,
)
from app.services.cricket_formats import is_bowler_credited_wicket


@dataclass
class ReconciliationFinding:
    scope: str  # MATCH | INNINGS | DELIVERY | SCORECARD
    severity: str  # ERROR | WARNING
    code: str
    message: str


@dataclass
class MatchReconciliationReport:
    match_id: uuid.UUID
    source_match_key: str | None
    is_reconciled: bool
    findings: list[ReconciliationFinding] = field(default_factory=list)
    innings_checked: int = 0
    deliveries_checked: int = 0


async def reconcile_match(
    session: AsyncSession, match_id: uuid.UUID
) -> MatchReconciliationReport:
    """Verify match team consistency, innings order, delivery totals, legal balls, and dismissals."""
    match = (await session.execute(select(Match).where(Match.id == match_id))).scalar_one_or_none()
    if not match:
        raise AppError("Match not found.", code="MATCH_NOT_FOUND", status_code=404)

    findings: list[ReconciliationFinding] = []
    allowed_team_ids = {match.team1_id, match.team2_id}

    match_teams = list(
        (await session.execute(select(MatchTeam).where(MatchTeam.match_id == match.id)))
        .scalars()
        .all()
    )
    if match_teams:
        mt_ids = {mt.team_id for mt in match_teams}
        if mt_ids != allowed_team_ids:
            findings.append(
                ReconciliationFinding(
                    "MATCH",
                    "ERROR",
                    "MATCH_TEAM_MISMATCH",
                    "match_teams entries do not match team1_id / team2_id on match.",
                )
            )

    innings_list = list(
        (
            await session.execute(
                select(Innings).where(Innings.match_id == match.id).order_by(Innings.innings_number.asc())
            )
        )
        .scalars()
        .all()
    )

    # Check innings order consistency
    expected_numbers = list(range(1, len(innings_list) + 1))
    actual_numbers = [inn.innings_number for inn in innings_list]
    if actual_numbers != expected_numbers:
        findings.append(
            ReconciliationFinding(
                "INNINGS",
                "ERROR",
                "INVALID_INNINGS_ORDER",
                f"Innings numbers {actual_numbers} are not contiguous starting at 1.",
            )
        )

    appearances = list(
        (await session.execute(select(PlayerAppearance).where(PlayerAppearance.match_id == match.id)))
        .scalars()
        .all()
    )
    squad_by_team: dict[uuid.UUID, set[uuid.UUID]] = {}
    for app in appearances:
        squad_by_team.setdefault(app.team_id, set()).add(app.player_id)

    total_deliveries_checked = 0

    for inn in innings_list:
        if inn.batting_team_id not in allowed_team_ids or inn.bowling_team_id not in allowed_team_ids:
            findings.append(
                ReconciliationFinding(
                    "INNINGS",
                    "ERROR",
                    "INNINGS_TEAM_NOT_IN_MATCH",
                    f"Innings {inn.innings_number} references teams outside match teams.",
                )
            )
        if inn.batting_team_id == inn.bowling_team_id:
            findings.append(
                ReconciliationFinding(
                    "INNINGS",
                    "ERROR",
                    "SAME_BATTING_BOWLING_TEAM",
                    f"Innings {inn.innings_number} has identical batting and bowling team.",
                )
            )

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
        total_deliveries_checked += len(deliveries)

        if not deliveries:
            continue

        deliv_runs_sum = 0
        deliv_legal_count = 0
        deliv_wicket_count = 0

        for d in deliveries:
            if d.batter_runs + d.extra_runs != d.total_runs and (
                d.batter_runs + d.extra_runs + d.penalty_runs != d.total_runs
            ):
                findings.append(
                    ReconciliationFinding(
                        "DELIVERY",
                        "ERROR",
                        "DELIVERY_RUN_ARITHMETIC_MISMATCH",
                        f"Innings {inn.innings_number} over {d.over_number}.{d.ball_sequence}: batter+extra+penalty != total_runs.",
                    )
                )
            # Check illegal delivery flag consistency
            extra_l = (d.extra_type or "").lower()
            if extra_l in {"wide", "wides", "wd", "noball", "no-ball", "nb"} and d.is_legal_ball:
                findings.append(
                    ReconciliationFinding(
                        "DELIVERY",
                        "ERROR",
                        "ILLEGAL_BALL_COUNTED_LEGAL",
                        f"Innings {inn.innings_number} over {d.over_number}.{d.ball_sequence}: '{extra_l}' marked as legal ball.",
                    )
                )

            if squad_by_team:
                bat_squad = squad_by_team.get(inn.batting_team_id, set())
                bowl_squad = squad_by_team.get(inn.bowling_team_id, set())
                if bat_squad and d.batter_id not in bat_squad:
                    findings.append(
                        ReconciliationFinding(
                            "DELIVERY",
                            "WARNING",
                            "BATTER_NOT_IN_APPEARANCES",
                            f"Batter {d.batter_id} missing from batting team player_appearances.",
                        )
                    )
                if bowl_squad and d.bowler_id not in bowl_squad:
                    findings.append(
                        ReconciliationFinding(
                            "DELIVERY",
                            "WARNING",
                            "BOWLER_NOT_IN_APPEARANCES",
                            f"Bowler {d.bowler_id} missing from bowling team player_appearances.",
                        )
                    )

            deliv_runs_sum += d.total_runs
            if d.is_legal_ball:
                deliv_legal_count += 1
            if d.is_wicket:
                deliv_wicket_count += 1

        if deliv_runs_sum != inn.total_runs:
            findings.append(
                ReconciliationFinding(
                    "INNINGS",
                    "ERROR",
                    "INNINGS_RUNS_MISMATCH",
                    f"Innings {inn.innings_number}: sum(deliveries.total_runs)={deliv_runs_sum} != innings.total_runs={inn.total_runs}.",
                )
            )
        if deliv_legal_count != inn.legal_balls:
            findings.append(
                ReconciliationFinding(
                    "INNINGS",
                    "ERROR",
                    "INNINGS_LEGAL_BALLS_MISMATCH",
                    f"Innings {inn.innings_number}: legal deliveries={deliv_legal_count} != innings.legal_balls={inn.legal_balls}.",
                )
            )
        if deliv_wicket_count != inn.wickets_lost:
            findings.append(
                ReconciliationFinding(
                    "INNINGS",
                    "ERROR",
                    "INNINGS_WICKETS_MISMATCH",
                    f"Innings {inn.innings_number}: delivery wickets={deliv_wicket_count} != innings.wickets_lost={inn.wickets_lost}.",
                )
            )

        # Scorecard batting reconciliation if scorecards exist for this innings
        sc_bat_sum = (
            await session.execute(
                select(func.coalesce(func.sum(Scorecard.runs), 0)).where(
                    Scorecard.match_id == match.id,
                    Scorecard.innings_number == inn.innings_number,
                    Scorecard.discipline == "BATTING",
                )
            )
        ).scalar_one()
        if sc_bat_sum and sc_bat_sum > inn.total_runs:
            findings.append(
                ReconciliationFinding(
                    "SCORECARD",
                    "ERROR",
                    "SCORECARD_BAT_EXCEEDS_INNINGS",
                    f"Innings {inn.innings_number}: scorecard batter runs ({sc_bat_sum}) exceed innings total ({inn.total_runs}).",
                )
            )

    has_errors = any(f.severity == "ERROR" for f in findings)
    return MatchReconciliationReport(
        match_id=match.id,
        source_match_key=match.source_match_key,
        is_reconciled=not has_errors,
        findings=findings,
        innings_checked=len(innings_list),
        deliveries_checked=total_deliveries_checked,
    )


async def rebuild_player_match_stats(
    session: AsyncSession,
    match_id: uuid.UUID,
    source_id: uuid.UUID | None = None,
    ingestion_job_id: uuid.UUID | None = None,
) -> int:
    """Compute canonical player_match_stats from validated deliveries and dismissals."""
    innings_rows = list(
        (await session.execute(select(Innings).where(Innings.match_id == match_id)))
        .scalars()
        .all()
    )
    if not innings_rows:
        return 0

    stats_by_player: dict[uuid.UUID, dict[str, Any]] = {}

    def _bucket(pid: uuid.UUID, team_id: uuid.UUID | None) -> dict[str, Any]:
        if pid not in stats_by_player:
            stats_by_player[pid] = {
                "team_id": team_id,
                "runs_scored": 0,
                "balls_faced": 0,
                "fours": 0,
                "sixes": 0,
                "dismissals_suffered": 0,
                "balls_bowled": 0,
                "runs_conceded": 0,
                "wickets_credited": 0,
                "maidens": 0,
            }
        elif stats_by_player[pid]["team_id"] is None and team_id is not None:
            stats_by_player[pid]["team_id"] = team_id
        return stats_by_player[pid]

    for inn in innings_rows:
        deliveries = list(
            (await session.execute(select(Delivery).where(Delivery.innings_id == inn.id)))
            .scalars()
            .all()
        )
        over_bowler_runs: dict[tuple[uuid.UUID, int], tuple[int, int]] = {}

        for d in deliveries:
            bat = _bucket(d.batter_id, inn.batting_team_id)
            bowl = _bucket(d.bowler_id, inn.bowling_team_id)

            extra_l = (d.extra_type or "").lower()
            is_wide = extra_l in {"wide", "wides", "wd"}
            is_bye_legbye = extra_l in {"bye", "byes", "legbye", "legbyes", "lb"}

            bat["runs_scored"] += d.batter_runs
            if not is_wide:
                bat["balls_faced"] += 1
            if d.batter_runs == 4:
                bat["fours"] += 1
            elif d.batter_runs == 6:
                bat["sixes"] += 1

            # Bowler runs conceded exclude byes, leg-byes, and penalty runs.
            bowler_conceded = d.batter_runs + (0 if is_bye_legbye else d.extra_runs)
            bowl["runs_conceded"] += bowler_conceded
            if d.is_legal_ball:
                bowl["balls_bowled"] += 1

            ov_key = (d.bowler_id, d.over_number)
            prev_balls, prev_runs = over_bowler_runs.get(ov_key, (0, 0))
            over_bowler_runs[ov_key] = (
                prev_balls + (1 if d.is_legal_ball else 0),
                prev_runs + bowler_conceded,
            )

            if d.is_wicket:
                out_pid = d.dismissed_player_id or d.batter_id
                _bucket(out_pid, inn.batting_team_id)["dismissals_suffered"] += 1
                if is_bowler_credited_wicket(d.dismissal_kind):
                    bowl["wickets_credited"] += 1

        for (bowler_id, _ov), (legal_b, ov_runs) in over_bowler_runs.items():
            if legal_b >= 6 and ov_runs == 0:
                stats_by_player[bowler_id]["maidens"] += 1

    await session.execute(delete(PlayerMatchStats).where(PlayerMatchStats.match_id == match_id))
    for pid, vals in stats_by_player.items():
        session.add(
            PlayerMatchStats(
                match_id=match_id,
                player_id=pid,
                team_id=vals["team_id"],
                runs_scored=vals["runs_scored"],
                balls_faced=vals["balls_faced"],
                fours=vals["fours"],
                sixes=vals["sixes"],
                dismissals_suffered=vals["dismissals_suffered"],
                balls_bowled=vals["balls_bowled"],
                runs_conceded=vals["runs_conceded"],
                wickets_credited=vals["wickets_credited"],
                maidens=vals["maidens"],
                source_id=source_id,
                ingestion_job_id=ingestion_job_id,
                transformation_version="1.0",
                validation_status="VALIDATED",
            )
        )
    await session.flush()
    return len(stats_by_player)
