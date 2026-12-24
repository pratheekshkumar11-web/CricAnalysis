"""Format-aware batting, bowling, phase, pace/spin, pressure dashboard & Phase 6 player profile analytics."""

import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models import (
    AuctionCandidate,
    Competition,
    DataSource,
    Delivery,
    DeliveryMatchState,
    Innings,
    MLModelRegistry,
    Match,
    Player,
    PlayerBattingStyle,
    PlayerBowlingStyle,
    PlayerReliabilityProfile,
    Season,
    Team,
    Venue,
)
from app.services.cricket_formats import FORMAT_BALLS_PER_OVER, is_bowler_credited_wicket
from app.services.player_insights import generate_strengths_and_weaknesses

WIDE_TYPES = frozenset({"wide", "wides", "wd"})
NOBALL_TYPES = frozenset({"noball", "no-ball", "nb"})
BYE_LEGBYE_TYPES = frozenset({"bye", "byes", "legbye", "legbyes", "lb", "penalty"})

SMALL_TOTAL_THRESHOLDS: dict[str, int] = {
    "T10": 90,
    "T20": 150,
    "HUNDRED": 125,
    "ODI": 220,
    "LIST_A": 220,
    "OTHER": 150,
}


def _classify_bowler_pace_spin(style_text: str | None) -> str:
    s = (style_text or "").lower()
    if not s:
        return "UNKNOWN"
    if any(
        tok in s
        for tok in ("spin", "orthodox", "chinaman", "legbreak", "offbreak", "googly", "slow")
    ):
        return "SPIN"
    return "PACE"


def _classify_batting_hand(style_text: str | None) -> str:
    s = (style_text or "").lower()
    if not s:
        return "UNKNOWN"
    if "left" in s or "lhb" in s:
        return "LHB"
    if "right" in s or "rhb" in s:
        return "RHB"
    return "UNKNOWN"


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
    bnd_pct = round((acc["boundaries_conceded"] * 100.0) / legal, 2) if legal > 0 else 0.0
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
        "boundary_conceded_percentage": bnd_pct,
        "maidens": maidens,
        "expected_runs_conceded": exp_r,
        "runs_saved_vs_expected": round(exp_r - runs, 2),
        "expected_wickets": exp_w,
        "wickets_above_expected": round(wkts - exp_w, 2),
    }


def _serialize_reliability(row: PlayerReliabilityProfile | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "discipline": row.discipline,
        "format_code": row.format_code,
        "calculation_version": row.calculation_version,
        "performance_quality_score": row.performance_quality_score,
        "reliability_score": row.reliability_score,
        "evidence_confidence_score": row.evidence_confidence_score,
        "raw_score": row.raw_score,
        "baseline_score": row.baseline_score,
        "adjusted_score": row.adjusted_score,
        "sample_size_n": row.sample_size_n,
        "matches_count": row.matches_count,
        "high_pressure_balls": row.high_pressure_balls,
        "shrinkage_k": row.shrinkage_k,
        "shrinkage_method": row.shrinkage_method,
        "ci_lower": row.ci_lower,
        "ci_upper": row.ci_upper,
        "variance_metric": row.variance_metric,
        "recent_form_score": row.recent_form_score,
        "data_coverage_pct": row.data_coverage_pct,
        "prediction_uncertainty": row.prediction_uncertainty,
        "details": row.details,
    }


async def list_player_analytics_directory(
    session: AsyncSession,
    q: str | None = None,
    format_code: str | None = None,
    competition_id: uuid.UUID | None = None,
    season_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
    country: str | None = None,
    primary_role: str | None = None,
    batting_style: str | None = None,
    bowling_style: str | None = None,
    auction_status: str | None = None,
    min_coverage_pct: float = 0.0,
    min_balls: int = 0,
    sort_by: str = "canonical_name",
    sort_dir: str = "asc",
    limit: int = 100,
) -> dict[str, Any]:
    """Return searchable, multi-facet filtered & sortable player directory with real DB stats."""
    players_stmt = select(Player).order_by(Player.canonical_name.asc())
    if q:
        players_stmt = players_stmt.where(Player.canonical_name.ilike(f"%{q.strip()}%"))
    if country:
        players_stmt = players_stmt.where(Player.country.ilike(f"%{country.strip()}%"))
    if primary_role:
        players_stmt = players_stmt.where(Player.primary_role.ilike(f"%{primary_role.strip()}%"))
    if batting_style:
        players_stmt = players_stmt.where(Player.batting_style.ilike(f"%{batting_style.strip()}%"))
    if bowling_style:
        players_stmt = players_stmt.where(Player.bowling_style.ilike(f"%{bowling_style.strip()}%"))

    players = list((await session.execute(players_stmt)).scalars().all())

    # Filter dropdown metadata loaded across full canonical universe
    comps = [
        {"id": c.id, "name": c.name, "format_code": c.format_code}
        for c in (await session.execute(select(Competition).order_by(Competition.name.asc()))).scalars().all()
    ]
    seasons = [
        {"id": s.id, "competition_id": s.competition_id, "label": s.label}
        for s in (await session.execute(select(Season).order_by(Season.label.desc()))).scalars().all()
    ]
    team_rows = (await session.execute(select(Team).order_by(Team.canonical_name.asc()))).scalars().all()
    team_name_by_id = {t.id: t.canonical_name for t in team_rows}
    teams_filter = [{"id": t.id, "name": t.canonical_name} for t in team_rows]

    all_p_meta = (
        await session.execute(
            select(Player.country, Player.primary_role, Player.batting_style, Player.bowling_style)
        )
    ).all()
    filters_payload = {
        "competitions": comps,
        "seasons": seasons,
        "teams": teams_filter,
        "countries": sorted({c for c, _, _, _ in all_p_meta if c}),
        "roles": sorted({r for _, r, _, _ in all_p_meta if r}),
        "batting_styles": sorted({bs for _, _, bs, _ in all_p_meta if bs}),
        "bowling_styles": sorted({bw for _, _, _, bw in all_p_meta if bw}),
    }
    derived_count = int(
        (await session.execute(select(func.count()).select_from(DeliveryMatchState))).scalar_one() or 0
    )

    if not players:
        return {"items": [], "total": 0, "derived_states_count": derived_count, "filters": filters_payload}

    # Auction availability lookup
    auction_rows = (
        await session.execute(
            select(AuctionCandidate).where(AuctionCandidate.player_id.is_not(None))
        )
    ).scalars().all()
    auction_by_pid: dict[uuid.UUID, AuctionCandidate] = {}
    for ac in auction_rows:
        if ac.player_id and ac.player_id not in auction_by_pid:
            auction_by_pid[ac.player_id] = ac

    # Reliability evidence confidence lookup (prefer matching format_code, else ALL)
    rel_fmt = format_code.upper() if format_code else "ALL"
    rel_rows = (
        await session.execute(
            select(PlayerReliabilityProfile).where(
                PlayerReliabilityProfile.format_code.in_([rel_fmt, "ALL"])
            )
        )
    ).scalars().all()
    conf_by_pid: dict[uuid.UUID, float] = {}
    for rr in rel_rows:
        if rr.player_id not in conf_by_pid or rr.format_code == rel_fmt:
            conf_by_pid[rr.player_id] = max(conf_by_pid.get(rr.player_id, 0.0), float(rr.evidence_confidence_score))

    # Fetch filtered deliveries joined to innings, matches & left-joined derived state presence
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
            Innings.batting_team_id,
            Innings.bowling_team_id,
            Match.id.label("match_id"),
            Match.format_code,
            DeliveryMatchState.id.label("state_id"),
        )
        .join(Innings, Delivery.innings_id == Innings.id)
        .join(Match, Innings.match_id == Match.id)
        .outerjoin(DeliveryMatchState, DeliveryMatchState.delivery_id == Delivery.id)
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
    player_teams: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    player_deliv_counts: dict[uuid.UUID, list[int]] = defaultdict(lambda: [0, 0])  # [total, with_state]
    player_matches_all: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)

    for r in rows:
        extra_l = (r.extra_type or "").lower()
        is_wide = extra_l in WIDE_TYPES
        is_bye_lb = extra_l in BYE_LEGBYE_TYPES
        has_state = 1 if r.state_id is not None else 0

        # Track teams & coverage
        player_teams[r.batter_id].add(r.batting_team_id)
        player_teams[r.bowler_id].add(r.bowling_team_id)
        player_deliv_counts[r.batter_id][0] += 1
        player_deliv_counts[r.batter_id][1] += has_state
        player_deliv_counts[r.bowler_id][0] += 1
        player_deliv_counts[r.bowler_id][1] += has_state
        player_matches_all[r.batter_id].add(r.match_id)
        player_matches_all[r.bowler_id].add(r.match_id)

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

    auction_filter = (auction_status or "ALL").upper()
    items: list[dict[str, Any]] = []
    for p in players:
        if team_id and team_id not in player_teams.get(p.id, set()):
            continue
        auc = auction_by_pid.get(p.id)
        p_auc_status = "OFFICIAL_POOL" if auc is not None else "GLOBAL_ONLY"
        if auction_filter in {"OFFICIAL_POOL", "GLOBAL_ONLY"} and p_auc_status != auction_filter:
            continue

        b_fin = _finalize_bat_acc(bat_map[p.id])
        bw_fin = _finalize_bowl_acc(bowl_map[p.id])
        total_balls = b_fin["balls_faced"] + bw_fin["legal_balls"]
        if total_balls < min_balls:
            continue
        if (format_code or competition_id or season_id) and total_balls == 0:
            continue

        d_tot, d_state = player_deliv_counts[p.id]
        cov_pct = round((d_state * 100.0) / d_tot, 1) if d_tot > 0 else 0.0
        if cov_pct < min_coverage_pct:
            continue

        t_names = sorted({team_name_by_id[tid] for tid in player_teams.get(p.id, set()) if tid in team_name_by_id})
        items.append(
            {
                "player_id": p.id,
                "canonical_name": p.canonical_name,
                "country": p.country,
                "primary_role": p.primary_role,
                "batting_style": p.batting_style,
                "bowling_style": p.bowling_style,
                "identity_status": p.identity_status,
                "image_url": None,  # No unverified external image sources attached
                "matches": len(player_matches_all[p.id]),
                "teams": t_names,
                "auction_status": p_auc_status,
                "auction_base_price": float(auc.base_price) if (auc and auc.base_price is not None) else None,
                "auction_currency": auc.currency if auc else None,
                "data_coverage_pct": cov_pct,
                "evidence_confidence_score": round(conf_by_pid[p.id], 1) if p.id in conf_by_pid else None,
                "batting_runs": b_fin["runs"],
                "batting_balls": b_fin["balls_faced"],
                "batting_average": b_fin["batting_average"],
                "batting_strike_rate": b_fin["strike_rate"],
                "bowling_wickets": bw_fin["wickets"],
                "bowling_balls": bw_fin["legal_balls"],
                "bowling_economy": bw_fin["economy_rate"],
            }
        )

    # Deterministic sorting with nulls placed last regardless of direction
    valid_sorts = {
        "canonical_name",
        "matches",
        "batting_runs",
        "batting_balls",
        "batting_average",
        "batting_strike_rate",
        "bowling_wickets",
        "bowling_economy",
        "data_coverage_pct",
    }
    sort_key = sort_by if sort_by in valid_sorts else "canonical_name"
    reverse = sort_dir.lower() == "desc"

    def _sort_val(item: dict[str, Any]) -> tuple[bool, Any]:
        val = item.get(sort_key)
        if isinstance(val, str):
            return (False, val.lower())
        if val is None:
            return (True, 0)
        return (False, float(val))

    if reverse:
        non_nulls = sorted([x for x in items if _sort_val(x)[0] is False], key=lambda x: _sort_val(x)[1], reverse=True)
        nulls = [x for x in items if _sort_val(x)[0] is True]
        items = non_nulls + nulls
    else:
        items.sort(key=_sort_val)

    return {
        "items": items[:limit],
        "total": len(items),
        "derived_states_count": derived_count,
        "filters": filters_payload,
    }


async def get_player_intelligence_analytics(
    session: AsyncSession,
    player_id: uuid.UUID,
    format_code: str | None = None,
    competition_id: uuid.UUID | None = None,
    season_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Compute complete 3-level Player Profile, Pressure Dashboard, Match Log, Evidence & Insights."""
    player = (await session.execute(select(Player).where(Player.id == player_id))).scalar_one_or_none()
    if not player:
        raise AppError("Player not found.", code="PLAYER_NOT_FOUND", status_code=404)

    # Preload bowling types & batting hands
    style_rows = (
        await session.execute(select(PlayerBowlingStyle.player_id, PlayerBowlingStyle.bowling_type))
    ).all()
    bowl_type_by_id: dict[uuid.UUID, str] = {pid: btype for pid, btype in style_rows}

    bat_hand_rows = (
        await session.execute(select(PlayerBattingStyle.player_id, PlayerBattingStyle.batting_hand))
    ).all()
    bat_hand_by_id: dict[uuid.UUID, str] = {pid: hand for pid, hand in bat_hand_rows}

    all_player_styles = (
        await session.execute(select(Player.id, Player.batting_style, Player.bowling_style))
    ).all()
    for pid, bats, bowls in all_player_styles:
        if pid not in bowl_type_by_id and bowls:
            bowl_type_by_id[pid] = _classify_bowler_pace_spin(bowls)
        if pid not in bat_hand_by_id and bats:
            bat_hand_by_id[pid] = _classify_batting_hand(bats)

    team_name_by_id = {
        t.id: t.canonical_name for t in (await session.execute(select(Team))).scalars().all()
    }

    stmt = (
        select(
            Delivery,
            Innings.id.label("inn_id"),
            Innings.innings_number,
            Innings.batting_team_id,
            Innings.bowling_team_id,
            Innings.target_runs.label("inn_target_runs"),
            Match.id.label("match_id"),
            Match.match_date,
            Match.format_code,
            Match.venue_name.label("match_venue_fallback"),
            Venue.canonical_name.label("venue_canonical"),
            Competition.name.label("competition_name"),
            Season.label.label("season_label"),
            DataSource.name.label("source_name"),
            DataSource.provider.label("source_provider"),
            DataSource.license_name.label("source_license"),
            DeliveryMatchState.innings_phase,
            DeliveryMatchState.batter_pressure_tier,
            DeliveryMatchState.bowler_pressure_tier,
            DeliveryMatchState.batter_pressure_score,
            DeliveryMatchState.bowler_pressure_score,
            DeliveryMatchState.wickets_lost,
            DeliveryMatchState.prev_over_wickets,
            DeliveryMatchState.target_runs.label("state_target_runs"),
            DeliveryMatchState.expected_runs,
            DeliveryMatchState.expected_wicket_prob,
        )
        .join(Innings, Delivery.innings_id == Innings.id)
        .join(Match, Innings.match_id == Match.id)
        .join(Competition, Match.competition_id == Competition.id)
        .join(Season, Match.season_id == Season.id)
        .outerjoin(Venue, Match.venue_id == Venue.id)
        .outerjoin(DataSource, Delivery.source_id == DataSource.id)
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
    bat_by_phase_bowl_type: dict[str, dict[str, Any]] = defaultdict(_empty_bat_acc)
    bat_chase = _empty_bat_acc()
    bat_collapse = _empty_bat_acc()

    bowl_overall = _empty_bowl_acc()
    bowl_by_phase: dict[str, dict[str, Any]] = defaultdict(_empty_bowl_acc)
    bowl_by_season: dict[str, dict[str, Any]] = defaultdict(_empty_bowl_acc)
    bowl_by_comp: dict[str, dict[str, Any]] = defaultdict(_empty_bowl_acc)
    bowl_by_format: dict[str, dict[str, Any]] = defaultdict(_empty_bowl_acc)
    bowl_by_pressure: dict[str, dict[str, Any]] = defaultdict(_empty_bowl_acc)
    bowl_vs_bat_hand: dict[str, dict[str, Any]] = defaultdict(_empty_bowl_acc)
    bowl_small_total = _empty_bowl_acc()

    match_roll: dict[uuid.UUID, dict[str, Any]] = {}
    player_teams: set[str] = set()
    sources_map: dict[str, dict[str, Any]] = {}
    has_derived_states = False
    deliveries_total = 0
    deliveries_with_state = 0
    bps_dist: dict[str, int] = {"LOW": 0, "MODERATE": 0, "HIGH": 0, "CRITICAL": 0, "UNCOMPUTED": 0}
    wps_dist: dict[str, int] = {"LOW": 0, "MODERATE": 0, "HIGH": 0, "CRITICAL": 0, "UNCOMPUTED": 0}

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

    def _ensure_match(row: Any, opponent: str) -> dict[str, Any]:
        if row.match_id not in match_roll:
            match_roll[row.match_id] = {
                "match_id": str(row.match_id),
                "match_date": row.match_date.isoformat() if row.match_date else None,
                "competition_name": row.competition_name,
                "season_label": row.season_label,
                "format_code": row.format_code,
                "venue_name": row.venue_canonical or row.match_venue_fallback or "Unspecified",
                "opponent_team": opponent,
                "source_name": row.source_name or "Unknown",
                "bat_runs": 0,
                "bat_balls": 0,
                "bat_dismissals": 0,
                "bat_expected_runs": 0.0,
                "bat_hp_balls": 0,
                "bowl_legal_balls": 0,
                "bowl_runs": 0,
                "bowl_wickets": 0,
                "bowl_expected_runs": 0.0,
                "bowl_hp_balls": 0,
                "bpo": FORMAT_BALLS_PER_OVER.get(row.format_code, 6),
                "has_derived_states": False,
            }
        return match_roll[row.match_id]

    for row in rows:
        d = row.Delivery
        extra_l = (d.extra_type or "").lower()
        is_wide = extra_l in WIDE_TYPES
        is_bye_lb = extra_l in BYE_LEGBYE_TYPES
        bpo = FORMAT_BALLS_PER_OVER.get(row.format_code, 6)
        phase = row.innings_phase or "UNCOMPUTED"
        b_tier = row.batter_pressure_tier or "UNCOMPUTED"
        w_tier = row.bowler_pressure_tier or "UNCOMPUTED"
        target_val = row.state_target_runs or row.inn_target_runs
        is_chase = bool(row.innings_number == 2 or (target_val is not None and target_val > 0))
        wickets_lost = int(row.wickets_lost) if row.wickets_lost is not None else 0
        prev_ov_w = int(row.prev_over_wickets) if row.prev_over_wickets is not None else 0
        is_collapse = (
            (phase in {"POWERPLAY", "EARLY"} and wickets_lost >= 3)
            or wickets_lost >= 5
            or prev_ov_w >= 1
        )

        deliveries_total += 1
        if row.innings_phase is not None:
            has_derived_states = True
            deliveries_with_state += 1

        src_key = row.source_name or "Unknown Source"
        if src_key not in sources_map:
            sources_map[src_key] = {
                "name": src_key,
                "provider": row.source_provider or "Manual Upload",
                "license_terms": row.source_license or "Not specified",
                "deliveries": 0,
            }
        sources_map[src_key]["deliveries"] += 1

        # Batting events
        if d.batter_id == player_id:
            if row.batting_team_id in team_name_by_id:
                player_teams.add(team_name_by_id[row.batting_team_id])
            opp = team_name_by_id.get(row.bowling_team_id, "Unknown")
            mr = _ensure_match(row, opp)
            if row.innings_phase is not None:
                mr["has_derived_states"] = True

            bps_dist[b_tier] = bps_dist.get(b_tier, 0) + 1
            btype = bowl_type_by_id.get(d.bowler_id, "UNKNOWN")
            _add_bat(bat_overall, row, is_wide, True)
            _add_bat(bat_by_phase[phase], row, is_wide, True)
            _add_bat(bat_by_season[row.season_label], row, is_wide, True)
            _add_bat(bat_by_comp[row.competition_name], row, is_wide, True)
            _add_bat(bat_by_format[row.format_code], row, is_wide, True)
            _add_bat(bat_by_pressure[b_tier], row, is_wide, True)
            if b_tier in {"HIGH", "CRITICAL"}:
                _add_bat(bat_by_pressure["HIGH_OR_CRITICAL"], row, is_wide, True)
            _add_bat(bat_vs_bowling_type[btype], row, is_wide, True)
            _add_bat(bat_by_phase_bowl_type[f"{phase}_VS_{btype}"], row, is_wide, True)
            if is_chase:
                _add_bat(bat_chase, row, is_wide, True)
            if is_collapse:
                _add_bat(bat_collapse, row, is_wide, True)

            mr["bat_runs"] += d.batter_runs
            if not is_wide:
                mr["bat_balls"] += 1
                if b_tier in {"HIGH", "CRITICAL"}:
                    mr["bat_hp_balls"] += 1
            if row.expected_runs is not None:
                mr["bat_expected_runs"] += float(row.expected_runs)

        # Non-striker run outs handled accurately
        if d.is_wicket and (d.dismissed_player_id or d.batter_id) == player_id:
            btype = bowl_type_by_id.get(d.bowler_id, "UNKNOWN")
            bat_overall["dismissals"] += 1
            bat_by_phase[phase]["dismissals"] += 1
            bat_by_season[row.season_label]["dismissals"] += 1
            bat_by_comp[row.competition_name]["dismissals"] += 1
            bat_by_format[row.format_code]["dismissals"] += 1
            bat_by_pressure[b_tier]["dismissals"] += 1
            if b_tier in {"HIGH", "CRITICAL"}:
                bat_by_pressure["HIGH_OR_CRITICAL"]["dismissals"] += 1
            bat_vs_bowling_type[btype]["dismissals"] += 1
            bat_by_phase_bowl_type[f"{phase}_VS_{btype}"]["dismissals"] += 1
            if is_chase:
                bat_chase["dismissals"] += 1
            if is_collapse:
                bat_collapse["dismissals"] += 1
            opp = team_name_by_id.get(row.bowling_team_id, "Unknown")
            _ensure_match(row, opp)["bat_dismissals"] += 1

        # Bowling events
        if d.bowler_id == player_id:
            if row.bowling_team_id in team_name_by_id:
                player_teams.add(team_name_by_id[row.bowling_team_id])
            opp = team_name_by_id.get(row.batting_team_id, "Unknown")
            mr = _ensure_match(row, opp)
            if row.innings_phase is not None:
                mr["has_derived_states"] = True

            wps_dist[w_tier] = wps_dist.get(w_tier, 0) + 1
            conceded = d.batter_runs + (0 if is_bye_lb else d.extra_runs)
            bhand = bat_hand_by_id.get(d.batter_id, "UNKNOWN")
            _add_bowl(bowl_overall, row, conceded, bpo)
            _add_bowl(bowl_by_phase[phase], row, conceded, bpo)
            _add_bowl(bowl_by_season[row.season_label], row, conceded, bpo)
            _add_bowl(bowl_by_comp[row.competition_name], row, conceded, bpo)
            _add_bowl(bowl_by_format[row.format_code], row, conceded, bpo)
            _add_bowl(bowl_by_pressure[w_tier], row, conceded, bpo)
            if w_tier in {"HIGH", "CRITICAL"}:
                _add_bowl(bowl_by_pressure["HIGH_OR_CRITICAL"], row, conceded, bpo)
            _add_bowl(bowl_vs_bat_hand[bhand], row, conceded, bpo)
            small_thresh = SMALL_TOTAL_THRESHOLDS.get(row.format_code, 150)
            if is_chase and target_val is not None and target_val <= small_thresh:
                _add_bowl(bowl_small_total, row, conceded, bpo)

            mr["bowl_runs"] += conceded
            if d.is_legal_ball:
                mr["bowl_legal_balls"] += 1
                if w_tier in {"HIGH", "CRITICAL"}:
                    mr["bowl_hp_balls"] += 1
            if d.is_wicket and is_bowler_credited_wicket(d.dismissal_kind):
                mr["bowl_wickets"] += 1
            if row.expected_runs is not None:
                mr["bowl_expected_runs"] += float(row.expected_runs)

    # Finalize match-by-match list chronologically
    match_by_match: list[dict[str, Any]] = []
    for mr in sorted(match_roll.values(), key=lambda x: (x["match_date"] or "", x["match_id"])):
        bpo_m = mr["bpo"]
        bat_sr = round((mr["bat_runs"] * 100.0) / mr["bat_balls"], 1) if mr["bat_balls"] > 0 else None
        bowl_econ = (
            round((mr["bowl_runs"] * bpo_m) / mr["bowl_legal_balls"], 2)
            if mr["bowl_legal_balls"] > 0
            else None
        )
        match_by_match.append(
            {
                "match_id": mr["match_id"],
                "match_date": mr["match_date"],
                "competition_name": mr["competition_name"],
                "season_label": mr["season_label"],
                "format_code": mr["format_code"],
                "venue_name": mr["venue_name"],
                "opponent_team": mr["opponent_team"],
                "source_name": mr["source_name"],
                "bat_runs": mr["bat_runs"],
                "bat_balls": mr["bat_balls"],
                "bat_dismissals": mr["bat_dismissals"],
                "bat_sr": bat_sr,
                "bat_expected_runs": round(mr["bat_expected_runs"], 2),
                "bat_delta_vs_expected": round(mr["bat_runs"] - mr["bat_expected_runs"], 2),
                "bat_hp_balls": mr["bat_hp_balls"],
                "bowl_overs": _overs_string(mr["bowl_legal_balls"], bpo_m),
                "bowl_legal_balls": mr["bowl_legal_balls"],
                "bowl_runs": mr["bowl_runs"],
                "bowl_wickets": mr["bowl_wickets"],
                "bowl_econ": bowl_econ,
                "bowl_expected_runs": round(mr["bowl_expected_runs"], 2),
                "bowl_runs_saved": round(mr["bowl_expected_runs"] - mr["bowl_runs"], 2),
                "bowl_hp_balls": mr["bowl_hp_balls"],
                "has_derived_states": mr["has_derived_states"],
            }
        )

    # Recent form (last 5 matches)
    recent_slice = match_by_match[-5:]
    rec_bat_r = sum(m["bat_runs"] for m in recent_slice)
    rec_bat_b = sum(m["bat_balls"] for m in recent_slice)
    rec_bat_d = sum(m["bat_dismissals"] for m in recent_slice)
    rec_bowl_lb = sum(m["bowl_legal_balls"] for m in recent_slice)
    rec_bowl_r = sum(m["bowl_runs"] for m in recent_slice)
    rec_bowl_w = sum(m["bowl_wickets"] for m in recent_slice)
    recent_form = {
        "matches_window": len(recent_slice),
        "runs": rec_bat_r,
        "balls_faced": rec_bat_b,
        "strike_rate": round((rec_bat_r * 100.0) / rec_bat_b, 1) if rec_bat_b > 0 else None,
        "average": round(rec_bat_r / rec_bat_d, 1) if rec_bat_d > 0 else None,
        "wickets": rec_bowl_w,
        "economy": round((rec_bowl_r * 6.0) / rec_bowl_lb, 2) if rec_bowl_lb > 0 else None,
        "runs_vs_expected": round(sum(m["bat_delta_vs_expected"] for m in recent_slice), 2),
    }

    # Finalize core blocks
    bat_overall_fin = _finalize_bat_acc(bat_overall)
    bat_phase_fin = {k: _finalize_bat_acc(v) for k, v in bat_by_phase.items()}
    bat_pressure_fin = {k: _finalize_bat_acc(v) for k, v in bat_by_pressure.items()}
    bat_vs_bt_fin = {k: _finalize_bat_acc(v) for k, v in bat_vs_bowling_type.items()}
    bat_phase_bt_fin = {k: _finalize_bat_acc(v) for k, v in bat_by_phase_bowl_type.items()}
    bat_chase_fin = _finalize_bat_acc(bat_chase)
    bat_collapse_fin = _finalize_bat_acc(bat_collapse)

    bowl_overall_fin = _finalize_bowl_acc(bowl_overall)
    bowl_phase_fin = {k: _finalize_bowl_acc(v) for k, v in bowl_by_phase.items()}
    bowl_pressure_fin = {k: _finalize_bowl_acc(v) for k, v in bowl_by_pressure.items()}
    bowl_vs_hand_fin = {k: _finalize_bowl_acc(v) for k, v in bowl_vs_bat_hand.items()}
    bowl_small_fin = _finalize_bowl_acc(bowl_small_total)

    bat_hp = bat_pressure_fin.get("HIGH_OR_CRITICAL") or _finalize_bat_acc(_empty_bat_acc())
    bowl_hp = bowl_pressure_fin.get("HIGH_OR_CRITICAL") or _finalize_bowl_acc(_empty_bowl_acc())

    pressure_dashboard = {
        "batter": {
            "pressure_strike_rate": bat_hp["strike_rate"] if bat_hp["balls_faced"] > 0 else None,
            "pressure_average": bat_hp["batting_average"],
            "pressure_dismissal_rate_per_100": bat_hp["dismissal_rate_per_100_balls"] if bat_hp["balls_faced"] > 0 else None,
            "high_pressure_innings": bat_hp["innings"],
            "high_pressure_balls": bat_hp["balls_faced"],
            "pressure_runs": bat_hp["runs"],
            "pressure_expected_runs": bat_hp["expected_runs"],
            "pressure_runs_above_expected": bat_hp["runs_above_expected"],
            "chase_performance": bat_chase_fin,
            "collapse_response": bat_collapse_fin,
            "death_over_performance": bat_phase_fin.get("DEATH"),
        },
        "bowler": {
            "pressure_economy": bowl_hp["economy_rate"] if bowl_hp["legal_balls"] > 0 else None,
            "pressure_wickets": bowl_hp["wickets"],
            "pressure_legal_balls": bowl_hp["legal_balls"],
            "pressure_dot_pct": bowl_hp["dot_ball_percentage"] if bowl_hp["legal_balls"] > 0 else None,
            "pressure_boundary_conceded_pct": bowl_hp["boundary_conceded_percentage"] if bowl_hp["legal_balls"] > 0 else None,
            "pressure_runs_saved_vs_expected": bowl_hp["runs_saved_vs_expected"],
            "pressure_wickets_above_expected": bowl_hp["wickets_above_expected"],
            "death_over_performance": bowl_phase_fin.get("DEATH"),
            "small_total_defence": bowl_small_fin,
        },
        "distribution": {
            "batter": bps_dist,
            "bowler": wps_dist,
        },
    }

    # Auction entries & reliability & approved ML models for Evidence View
    auc_rows = (
        await session.execute(
            select(AuctionCandidate).where(AuctionCandidate.player_id == player_id)
        )
    ).scalars().all()
    auction_entries = [
        {
            "competition_name": a.competition_name,
            "season_label": a.season_label,
            "registered_role": a.registered_role,
            "base_price": float(a.base_price) if a.base_price is not None else None,
            "currency": a.currency,
            "is_overseas": a.is_overseas,
            "capped_status": a.capped_status,
        }
        for a in auc_rows
    ]

    rel_fmt = format_code.upper() if format_code else "ALL"
    rel_rows = (
        await session.execute(
            select(PlayerReliabilityProfile).where(
                PlayerReliabilityProfile.player_id == player_id,
                PlayerReliabilityProfile.format_code.in_([rel_fmt, "ALL"]),
            )
        )
    ).scalars().all()
    rel_bat: PlayerReliabilityProfile | None = None
    rel_bowl: PlayerReliabilityProfile | None = None
    for rr in rel_rows:
        if rr.discipline == "BATTING" and (rel_bat is None or rr.format_code == rel_fmt):
            rel_bat = rr
        if rr.discipline == "BOWLING" and (rel_bowl is None or rr.format_code == rel_fmt):
            rel_bowl = rr

    approved_models = (
        await session.execute(
            select(MLModelRegistry)
            .where(MLModelRegistry.approval_status == "APPROVED")
            .order_by(MLModelRegistry.task_domain.asc(), MLModelRegistry.task_name.asc())
        )
    ).scalars().all()

    data_cov_pct = round((deliveries_with_state * 100.0) / deliveries_total, 1) if deliveries_total > 0 else 0.0
    evidence_view = {
        "total_matches": len(match_by_match),
        "batting_balls": bat_overall_fin["balls_faced"],
        "bowling_legal_balls": bowl_overall_fin["legal_balls"],
        "high_pressure_batting_balls": bat_hp["balls_faced"],
        "high_pressure_bowling_balls": bowl_hp["legal_balls"],
        "data_coverage_pct": data_cov_pct,
        "data_sources": list(sources_map.values()),
        "ml_predictions_status": "APPROVED_MODELS" if approved_models else "AWAITING_DATA",
        "ml_models": [
            {
                "model_name": m.model_name,
                "task_domain": m.task_domain,
                "task_name": m.task_name,
                "algorithm": m.algorithm,
                "model_version": m.model_version,
                "feature_version": m.feature_version,
                "metrics": m.metrics,
            }
            for m in approved_models
        ],
        "reliability_summary": {
            "batting": _serialize_reliability(rel_bat),
            "bowling": _serialize_reliability(rel_bowl),
        },
    }

    insights = generate_strengths_and_weaknesses(
        batting_overall=bat_overall_fin,
        batting_by_phase=bat_phase_fin,
        batting_vs_bowling_type=bat_vs_bt_fin,
        batting_by_phase_bowl_type=bat_phase_bt_fin,
        bowling_overall=bowl_overall_fin,
        bowling_by_phase=bowl_phase_fin,
        pressure_dashboard=pressure_dashboard,
    )

    return {
        "player": {
            "id": player.id,
            "canonical_name": player.canonical_name,
            "country": player.country,
            "primary_role": player.primary_role,
            "batting_style": player.batting_style,
            "bowling_style": player.bowling_style,
            "bowling_category": bowl_type_by_id.get(player.id, "UNKNOWN"),
            "batting_hand": bat_hand_by_id.get(player.id, "UNKNOWN"),
            "identity_status": player.identity_status,
            "image_url": None,
            "auction_status": "OFFICIAL_POOL" if auction_entries else "GLOBAL_ONLY",
            "auction_entries": auction_entries,
            "teams": sorted(player_teams),
        },
        "pressure_states_computed": has_derived_states,
        "batting": {
            "overall": bat_overall_fin,
            "by_phase": bat_phase_fin,
            "by_pressure_tier": bat_pressure_fin,
            "vs_bowling_type": bat_vs_bt_fin,
            "by_phase_and_bowling_type": bat_phase_bt_fin,
            "by_season": {k: _finalize_bat_acc(v) for k, v in sorted(bat_by_season.items())},
            "by_competition": {k: _finalize_bat_acc(v) for k, v in sorted(bat_by_comp.items())},
            "by_format": {k: _finalize_bat_acc(v) for k, v in sorted(bat_by_format.items())},
        },
        "bowling": {
            "overall": bowl_overall_fin,
            "by_phase": bowl_phase_fin,
            "by_pressure_tier": bowl_pressure_fin,
            "vs_batting_hand": bowl_vs_hand_fin,
            "by_season": {k: _finalize_bowl_acc(v) for k, v in sorted(bowl_by_season.items())},
            "by_competition": {k: _finalize_bowl_acc(v) for k, v in sorted(bowl_by_comp.items())},
            "by_format": {k: _finalize_bowl_acc(v) for k, v in sorted(bowl_by_format.items())},
        },
        "pressure_dashboard": pressure_dashboard,
        "match_by_match": match_by_match,
        "recent_form": recent_form,
        "evidence_view": evidence_view,
        "strengths_and_weaknesses": insights,
    }
