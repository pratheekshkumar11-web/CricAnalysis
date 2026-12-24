"""Format-aware batting, bowling, phase, pace/spin, and pressure performance analytics."""

import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models import (
    Competition,
    Delivery,
    DeliveryMatchState,
    Innings,
    Match,
    Player,
    PlayerBowlingStyle,
    Season,
)
from app.services.cricket_formats import FORMAT_BALLS_PER_OVER, is_bowler_credited_wicket

WIDE_TYPES = frozenset({"wide", "wides", "wd"})
NOBALL_TYPES = frozenset({"noball", "no-ball", "nb"})
BYE_LEGBYE_TYPES = frozenset({"bye", "byes", "legbye", "legbyes", "lb", "penalty"})


def _classify_bowler_pace_spin(style_text: str | None) -> str:
    s = (style_text or "").lower()
    if not s:
        return "UNKNOWN"
    if any(tok in s for tok in ("spin", "orthodox", "chinaman", "legbreak", "offbreak", "googly", "slow")):
        return "SPIN"
    return "PACE"


def _overs_string(legal_balls: int, balls_per_over: int = 6) -> str:
    bpo = max(1, balls_per_over)
    return f"{legal_balls // bpo}.{legal_balls % bpo}"


def _empty_bat_acc() -> dict[str, Any]:
    return {
        "matches": set(),
        "innings": set(),
        "runs": 0,
        "balls_faced": 0,
        "fours": 0,
        "sixes": 0,
        "dots": 0,
        "dismissals": 0,
        "expected_runs": 0.0,
    }


def _finalize_bat_acc(acc: dict[str, Any]) -> dict[str, Any]:
    inn_count = len(acc["innings"])
    dismissals = acc["dismissals"]
    balls = acc["balls_faced"]
    runs = acc["runs"]
    not_outs = max(0, inn_count - dismissals)
    avg = round(runs / dismissals, 2) if dismissals > 0 else None
    sr = round((runs * 100.0) / balls, 2) if balls > 0 else 0.0
    boundary_pct = round(((acc["fours"] + acc["sixes"]) * 100.0) / balls, 2) if balls > 0 else 0.0
    dot_pct = round((acc["dots"] * 100.0) / balls, 2) if balls > 0 else 0.0
    dismissal_freq = round(dismissals / inn_count, 3) if inn_count > 0 else 0.0
    dismissal_rate_pct = round((dismissals * 100.0) / balls, 2) if balls > 0 else 0.0
    exp_r = round(acc["expected_runs"], 2)
    return {
        "matches": len(acc["matches"]),
        "innings": inn_count,
        "not_outs": not_outs,
        "runs": runs,
        "balls_faced": balls,
        "batting_average": avg,
        "strike_rate": sr,
        "fours": acc["fours"],
        "sixes": acc["sixes"],
        "boundary_percentage": boundary_pct,
        "dot_ball_percentage": dot_pct,
        "dismissals": dismissals,
        "dismissal_frequency": dismissal_freq,
        "dismissal_rate_per_100_balls": dismissal_rate_pct,
        "expected_runs": exp_r,
        "runs_above_expected": round(runs - exp_r, 2),
    }


def _empty_bowl_acc() -> dict[str, Any]:
    return {
        "matches": set(),
        "legal_balls": 0,
        "runs_conceded": 0,
        "wickets": 0,
        "dots": 0,
        "boundaries_conceded": 0,
        "expected_runs": 0.0,
        "expected_wickets": 0.0,
        "over_map": defaultdict(lambda: [0, 0]),  # (innings_id, over_num) -> [legal_balls, runs]
        "bpo": 6,
    }


def _finalize_bowl_acc(acc: dict[str, Any]) -> dict[str, Any]:
    legal = acc["legal_balls"]
    runs = acc["runs_conceded"]
    wkts = acc["wickets"]
    bpo = acc.get("bpo", 6)
    maidens = sum(1 for lb, r in acc["over_map"].values() if lb >= bpo and r == 0)
    avg = round(runs / wkts, 2) if wkts > 0 else None
    econ = round((runs * bpo) / legal, 2) if legal > 0 else 0.0
    sr = round(legal / wkts, 2) if wkts > 0 else None
    dot_pct = round((acc["dots"] * 100.0) / legal, 2) if legal > 0 else 0.0
    exp_r = round(acc["expected_runs"], 2)
    exp_w = round(acc["expected_wickets"], 2)
    return {
        "matches": len(acc["matches"]),
        "overs": _overs_string(legal, bpo),
        "legal_balls": legal,
        "runs_conceded": runs,
        "wickets": wkts,
        "bowling_average": avg,
        "economy_rate": econ,
        "bowling_strike_rate": sr,
        "dot_ball_percentage": dot_pct,
        "boundaries_conceded": acc["boundaries_conceded"],
        "maidens": maidens,
        "expected_runs_conceded": exp_r,
        "runs_saved_vs_expected": round(exp_r - runs, 2),
        "expected_wickets": exp_w,
        "wickets_above_expected": round(wkts - exp_w, 2),
    }


async def list_player_analytics_directory(
    session: AsyncSession,
    q: str | None = None,
    format_code: str | None = None,
    competition_id: uuid.UUID | None = None,
    season_id: uuid.UUID | None = None,
    country: str | None = None,
    primary_role: str | None = None,
    min_balls: int = 0,
    limit: int = 100,
) -> dict[str, Any]:
    """Return searchable player directory with actual aggregated batting & bowling summaries."""
    players_stmt = select(Player).order_by(Player.canonical_name.asc())
    if q:
        players_stmt = players_stmt.where(Player.canonical_name.ilike(f"%{q.strip()}%"))
    if country:
        players_stmt = players_stmt.where(Player.country.ilike(f"%{country.strip()}%"))
    if primary_role:
        players_stmt = players_stmt.where(Player.primary_role.ilike(f"%{primary_role.strip()}%"))

    players = list((await session.execute(players_stmt)).scalars().all())
    if not players:
        return {"items": [], "total": 0, "filters": {"competitions": [], "seasons": []}}

    # Fetch filtered deliveries joined to innings & matches in one parameterized query
    deliv_stmt = (
        select(
            Delivery.batter_id,
            Delivery.bowler_id,
            Delivery.dismissed_player_id,
            Delivery.batter_runs,
            Delivery.extra_runs,
            Delivery.extra_type,
            Delivery.is_legal_ball,
            Delivery.is_wicket,
            Delivery.dismissal_kind,
            Innings.id.label("innings_id"),
            Match.id.label("match_id"),
            Match.format_code,
        )
        .join(Innings, Delivery.innings_id == Innings.id)
        .join(Match, Innings.match_id == Match.id)
    )
    if format_code:
        deliv_stmt = deliv_stmt.where(Match.format_code == format_code.upper())
    if competition_id:
        deliv_stmt = deliv_stmt.where(Match.competition_id == competition_id)
    if season_id:
        deliv_stmt = deliv_stmt.where(Match.season_id == season_id)

    rows = (await session.execute(deliv_stmt)).all()

    bat_map: dict[uuid.UUID, dict[str, Any]] = defaultdict(_empty_bat_acc)
    bowl_map: dict[uuid.UUID, dict[str, Any]] = defaultdict(_empty_bowl_acc)

    for r in rows:
        extra_l = (r.extra_type or "").lower()
        is_wide = extra_l in WIDE_TYPES
        is_bye_lb = extra_l in BYE_LEGBYE_TYPES

        # Batting aggregation (wides excluded from balls faced; batter_runs credited strictly)
        b = bat_map[r.batter_id]
        b["matches"].add(r.match_id)
        b["innings"].add(r.innings_id)
        b["runs"] += r.batter_runs
        if not is_wide:
            b["balls_faced"] += 1
            if r.batter_runs == 0:
                b["dots"] += 1
        if r.batter_runs == 4:
            b["fours"] += 1
        elif r.batter_runs == 6:
            b["sixes"] += 1
        if r.is_wicket:
            out_pid = r.dismissed_player_id or r.batter_id
            bat_map[out_pid]["dismissals"] += 1

        # Bowling aggregation
        bw = bowl_map[r.bowler_id]
        bw["matches"].add(r.match_id)
        bw["bpo"] = FORMAT_BALLS_PER_OVER.get(r.format_code, 6)
        conceded = r.batter_runs + (0 if is_bye_lb else r.extra_runs)
        bw["runs_conceded"] += conceded
        if r.is_legal_ball:
            bw["legal_balls"] += 1
            if conceded == 0:
                bw["dots"] += 1
        if r.is_wicket and is_bowler_credited_wicket(r.dismissal_kind):
            bw["wickets"] += 1

    items: list[dict[str, Any]] = []
    for p in players:
        b_fin = _finalize_bat_acc(bat_map[p.id])
        bw_fin = _finalize_bowl_acc(bowl_map[p.id])
        total_balls = b_fin["balls_faced"] + bw_fin["legal_balls"]
        if total_balls < min_balls:
            continue
        if (format_code or competition_id or season_id) and total_balls == 0:
            continue
        items.append(
            {
                "player_id": p.id,
                "canonical_name": p.canonical_name,
                "country": p.country,
                "primary_role": p.primary_role,
                "batting_style": p.batting_style,
                "bowling_style": p.bowling_style,
                "identity_status": p.identity_status,
                "batting_runs": b_fin["runs"],
                "batting_balls": b_fin["balls_faced"],
                "batting_average": b_fin["batting_average"],
                "batting_strike_rate": b_fin["strike_rate"],
                "bowling_wickets": bw_fin["wickets"],
                "bowling_balls": bw_fin["legal_balls"],
                "bowling_economy": bw_fin["economy_rate"],
            }
        )

    comps = [
        {"id": c.id, "name": c.name, "format_code": c.format_code}
        for c in (await session.execute(select(Competition).order_by(Competition.name.asc()))).scalars().all()
    ]
    seasons = [
        {"id": s.id, "competition_id": s.competition_id, "label": s.label}
        for s in (await session.execute(select(Season).order_by(Season.label.desc()))).scalars().all()
    ]
    derived_count = int((await session.execute(select(func.count()).select_from(DeliveryMatchState))).scalar_one() or 0)

    return {
        "items": items[:limit],
        "total": len(items),
        "derived_states_count": derived_count,
        "filters": {"competitions": comps, "seasons": seasons},
    }


async def get_player_intelligence_analytics(
    session: AsyncSession,
    player_id: uuid.UUID,
    format_code: str | None = None,
    competition_id: uuid.UUID | None = None,
    season_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Compute comprehensive batting, bowling, phase, pace/spin, and pressure analytics."""
    player = (await session.execute(select(Player).where(Player.id == player_id))).scalar_one_or_none()
    if not player:
        raise AppError("Player not found.", code="PLAYER_NOT_FOUND", status_code=404)

    # Preload bowler styles so batter vs pace/spin splits work cleanly
    style_rows = (
        await session.execute(select(PlayerBowlingStyle.player_id, PlayerBowlingStyle.bowling_type))
    ).all()
    bowl_type_by_id: dict[uuid.UUID, str] = {pid: btype for pid, btype in style_rows}
    all_player_styles = (await session.execute(select(Player.id, Player.bowling_style))).all()
    for pid, bs in all_player_styles:
        if pid not in bowl_type_by_id and bs:
            bowl_type_by_id[pid] = _classify_bowler_pace_spin(bs)

    stmt = (
        select(
            Delivery,
            Innings.id.label("inn_id"),
            Innings.innings_number,
            Match.id.label("match_id"),
            Match.format_code,
            Competition.name.label("competition_name"),
            Season.label.label("season_label"),
            DeliveryMatchState.innings_phase,
            DeliveryMatchState.batter_pressure_tier,
            DeliveryMatchState.bowler_pressure_tier,
            DeliveryMatchState.batter_pressure_score,
            DeliveryMatchState.bowler_pressure_score,
            DeliveryMatchState.expected_runs,
            DeliveryMatchState.expected_wicket_prob,
        )
        .join(Innings, Delivery.innings_id == Innings.id)
        .join(Match, Innings.match_id == Match.id)
        .join(Competition, Match.competition_id == Competition.id)
        .join(Season, Match.season_id == Season.id)
        .outerjoin(DeliveryMatchState, DeliveryMatchState.delivery_id == Delivery.id)
        .where(
            (Delivery.batter_id == player_id)
            | (Delivery.bowler_id == player_id)
            | (Delivery.dismissed_player_id == player_id)
        )
    )
    if format_code:
        stmt = stmt.where(Match.format_code == format_code.upper())
    if competition_id:
        stmt = stmt.where(Match.competition_id == competition_id)
    if season_id:
        stmt = stmt.where(Match.season_id == season_id)

    rows = (await session.execute(stmt)).all()

    bat_overall = _empty_bat_acc()
    bat_by_phase: dict[str, dict[str, Any]] = defaultdict(_empty_bat_acc)
    bat_by_season: dict[str, dict[str, Any]] = defaultdict(_empty_bat_acc)
    bat_by_comp: dict[str, dict[str, Any]] = defaultdict(_empty_bat_acc)
    bat_by_format: dict[str, dict[str, Any]] = defaultdict(_empty_bat_acc)
    bat_by_pressure: dict[str, dict[str, Any]] = defaultdict(_empty_bat_acc)
    bat_vs_bowling_type: dict[str, dict[str, Any]] = defaultdict(_empty_bat_acc)

    bowl_overall = _empty_bowl_acc()
    bowl_by_phase: dict[str, dict[str, Any]] = defaultdict(_empty_bowl_acc)
    bowl_by_season: dict[str, dict[str, Any]] = defaultdict(_empty_bowl_acc)
    bowl_by_comp: dict[str, dict[str, Any]] = defaultdict(_empty_bowl_acc)
    bowl_by_format: dict[str, dict[str, Any]] = defaultdict(_empty_bowl_acc)
    bowl_by_pressure: dict[str, dict[str, Any]] = defaultdict(_empty_bowl_acc)

    has_derived_states = False

    def _add_bat(acc: dict[str, Any], row: Any, is_wide: bool, is_batter_ball: bool) -> None:
        d = row.Delivery
        acc["matches"].add(row.match_id)
        acc["innings"].add(row.inn_id)
        if is_batter_ball:
            acc["runs"] += d.batter_runs
            if not is_wide:
                acc["balls_faced"] += 1
                if d.batter_runs == 0:
                    acc["dots"] += 1
            if d.batter_runs == 4:
                acc["fours"] += 1
            elif d.batter_runs == 6:
                acc["sixes"] += 1
            if row.expected_runs is not None:
                acc["expected_runs"] += float(row.expected_runs)

    def _add_bowl(acc: dict[str, Any], row: Any, conceded: int, bpo: int) -> None:
        d = row.Delivery
        acc["matches"].add(row.match_id)
        acc["bpo"] = bpo
        acc["runs_conceded"] += conceded
        if d.is_legal_ball:
            acc["legal_balls"] += 1
            if conceded == 0:
                acc["dots"] += 1
        if d.batter_runs in (4, 6):
            acc["boundaries_conceded"] += 1
        if d.is_wicket and is_bowler_credited_wicket(d.dismissal_kind):
            acc["wickets"] += 1
        ov_key = (row.inn_id, d.over_number)
        acc["over_map"][ov_key][0] += 1 if d.is_legal_ball else 0
        acc["over_map"][ov_key][1] += conceded
        if row.expected_runs is not None:
            acc["expected_runs"] += float(row.expected_runs)
        if row.expected_wicket_prob is not None:
            acc["expected_wickets"] += float(row.expected_wicket_prob)

    for row in rows:
        d = row.Delivery
        extra_l = (d.extra_type or "").lower()
        is_wide = extra_l in WIDE_TYPES
        is_bye_lb = extra_l in BYE_LEGBYE_TYPES
        bpo = FORMAT_BALLS_PER_OVER.get(row.format_code, 6)
        phase = row.innings_phase or "UNCOMPUTED"
        b_tier = row.batter_pressure_tier or "UNCOMPUTED"
        w_tier = row.bowler_pressure_tier or "UNCOMPUTED"
        if row.innings_phase is not None:
            has_derived_states = True

        # Batting events
        if d.batter_id == player_id:
            _add_bat(bat_overall, row, is_wide, True)
            _add_bat(bat_by_phase[phase], row, is_wide, True)
            _add_bat(bat_by_season[row.season_label], row, is_wide, True)
            _add_bat(bat_by_comp[row.competition_name], row, is_wide, True)
            _add_bat(bat_by_format[row.format_code], row, is_wide, True)
            _add_bat(bat_by_pressure[b_tier], row, is_wide, True)
            if b_tier in {"HIGH", "CRITICAL"}:
                _add_bat(bat_by_pressure["HIGH_OR_CRITICAL"], row, is_wide, True)
            btype = bowl_type_by_id.get(d.bowler_id, "UNKNOWN")
            _add_bat(bat_vs_bowling_type[btype], row, is_wide, True)

        # Handle non-striker run outs cleanly
        if d.is_wicket and (d.dismissed_player_id or d.batter_id) == player_id:
            bat_overall["dismissals"] += 1
            bat_by_phase[phase]["dismissals"] += 1
            bat_by_season[row.season_label]["dismissals"] += 1
            bat_by_comp[row.competition_name]["dismissals"] += 1
            bat_by_format[row.format_code]["dismissals"] += 1
            bat_by_pressure[b_tier]["dismissals"] += 1
            if b_tier in {"HIGH", "CRITICAL"}:
                bat_by_pressure["HIGH_OR_CRITICAL"]["dismissals"] += 1
            btype = bowl_type_by_id.get(d.bowler_id, "UNKNOWN")
            bat_vs_bowling_type[btype]["dismissals"] += 1

        # Bowling events
        if d.bowler_id == player_id:
            conceded = d.batter_runs + (0 if is_bye_lb else d.extra_runs)
            _add_bowl(bowl_overall, row, conceded, bpo)
            _add_bowl(bowl_by_phase[phase], row, conceded, bpo)
            _add_bowl(bowl_by_season[row.season_label], row, conceded, bpo)
            _add_bowl(bowl_by_comp[row.competition_name], row, conceded, bpo)
            _add_bowl(bowl_by_format[row.format_code], row, conceded, bpo)
            _add_bowl(bowl_by_pressure[w_tier], row, conceded, bpo)
            if w_tier in {"HIGH", "CRITICAL"}:
                _add_bowl(bowl_by_pressure["HIGH_OR_CRITICAL"], row, conceded, bpo)

    return {
        "player": {
            "id": player.id,
            "canonical_name": player.canonical_name,
            "country": player.country,
            "primary_role": player.primary_role,
            "batting_style": player.batting_style,
            "bowling_style": player.bowling_style,
            "bowling_category": bowl_type_by_id.get(player.id, "UNKNOWN"),
            "identity_status": player.identity_status,
        },
        "pressure_states_computed": has_derived_states,
        "batting": {
            "overall": _finalize_bat_acc(bat_overall),
            "by_phase": {k: _finalize_bat_acc(v) for k, v in bat_by_phase.items()},
            "by_pressure_tier": {k: _finalize_bat_acc(v) for k, v in bat_by_pressure.items()},
            "vs_bowling_type": {k: _finalize_bat_acc(v) for k, v in bat_vs_bowling_type.items()},
            "by_season": {k: _finalize_bat_acc(v) for k, v in sorted(bat_by_season.items())},
            "by_competition": {k: _finalize_bat_acc(v) for k, v in sorted(bat_by_comp.items())},
            "by_format": {k: _finalize_bat_acc(v) for k, v in sorted(bat_by_format.items())},
        },
        "bowling": {
            "overall": _finalize_bowl_acc(bowl_overall),
            "by_phase": {k: _finalize_bowl_acc(v) for k, v in bowl_by_phase.items()},
            "by_pressure_tier": {k: _finalize_bowl_acc(v) for k, v in bowl_by_pressure.items()},
            "by_season": {k: _finalize_bowl_acc(v) for k, v in sorted(bowl_by_season.items())},
            "by_competition": {k: _finalize_bowl_acc(v) for k, v in sorted(bowl_by_comp.items())},
            "by_format": {k: _finalize_bowl_acc(v) for k, v in sorted(bowl_by_format.items())},
        },
    }
