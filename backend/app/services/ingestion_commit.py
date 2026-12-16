"""Commits validated staged records into canonical PostgreSQL tables and Parquet lakehouse."""

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import (
    AuctionCandidate,
    Competition,
    Delivery,
    ExternalSourceMapping,
    IngestionJob,
    Innings,
    Match,
    Player,
    PlayerAppearance,
    PlayerStatRecord,
    ScorecardEntry,
    Season,
    Team,
)


def _clean_str(val: Any) -> str | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip()
    return s or None


def _parse_date_safe(val: Any) -> date:
    s = _clean_str(val)
    if not s:
        return date(2000, 1, 1)
    return date.fromisoformat(s[:10])


async def _get_or_create_competition(
    session: AsyncSession, name: str, format_code: str = "T20", tier: str = "DOMESTIC", country: str | None = None
) -> Competition:
    existing = (
        await session.execute(select(Competition).where(Competition.name == name))
    ).scalar_one_or_none()
    if existing:
        return existing
    comp = Competition(
        name=name,
        format_code=format_code.upper(),
        competition_tier=tier,
        country=country,
    )
    session.add(comp)
    await session.flush()
    return comp


async def _get_or_create_season(
    session: AsyncSession, competition_id: Any, label: str
) -> Season:
    existing = (
        await session.execute(
            select(Season).where(Season.competition_id == competition_id, Season.label == label)
        )
    ).scalar_one_or_none()
    if existing:
        return existing
    season = Season(competition_id=competition_id, label=label)
    session.add(season)
    await session.flush()
    return season


async def _get_or_create_team(
    session: AsyncSession, name: str, short_name: str | None = None, team_type: str = "FRANCHISE"
) -> Team:
    existing = (
        await session.execute(select(Team).where(Team.canonical_name == name))
    ).scalar_one_or_none()
    if existing:
        return existing
    team = Team(canonical_name=name, short_name=short_name, team_type=team_type)
    session.add(team)
    await session.flush()
    return team


async def _resolve_or_create_player(
    session: AsyncSession,
    data_source_id: Any,
    name: str,
    external_key: str | None = None,
    extras: dict[str, Any] | None = None,
) -> tuple[Player, bool]:
    """Return (Player, was_newly_created). Never merges ambiguous names blindly."""
    existing = (
        await session.execute(select(Player).where(Player.canonical_name == name))
    ).scalar_one_or_none()
    if existing:
        return existing, False

    info = extras or {}
    dob_str = _clean_str(info.get("date_of_birth"))
    player = Player(
        canonical_name=name,
        country=_clean_str(info.get("country")),
        date_of_birth=date.fromisoformat(dob_str[:10]) if dob_str else None,
        batting_style=_clean_str(info.get("batting_style")),
        bowling_style=_clean_str(info.get("bowling_style")),
        primary_role=_clean_str(info.get("primary_role")),
        is_wicketkeeper=bool(info.get("is_wicketkeeper") or False),
    )
    session.add(player)
    await session.flush()

    ext_k = external_key or name
    mapping = (
        await session.execute(
            select(ExternalSourceMapping).where(
                ExternalSourceMapping.data_source_id == data_source_id,
                ExternalSourceMapping.entity_type == "PLAYER",
                ExternalSourceMapping.external_key == ext_k,
            )
        )
    ).scalar_one_or_none()
    if not mapping:
        session.add(
            ExternalSourceMapping(
                data_source_id=data_source_id,
                entity_type="PLAYER",
                external_key=ext_k,
                external_name=name,
                canonical_entity_id=player.id,
                match_status="RESOLVED",
                confidence=1.0,
            )
        )
    return player, True


async def _get_or_create_match_stub(
    session: AsyncSession,
    match_key: str,
    competition_name: str,
    season_label: str,
    format_code: str,
    match_date: date,
    team1_name: str,
    team2_name: str,
) -> Match:
    existing = (
        await session.execute(select(Match).where(Match.source_match_key == match_key))
    ).scalar_one_or_none()
    if existing:
        return existing
    comp = await _get_or_create_competition(session, competition_name, format_code=format_code)
    season = await _get_or_create_season(session, comp.id, season_label)
    t1 = await _get_or_create_team(session, team1_name)
    t2 = await _get_or_create_team(session, team2_name)
    m = Match(
        source_match_key=match_key,
        competition_id=comp.id,
        season_id=season.id,
        format_code=format_code.upper(),
        match_date=match_date,
        team1_id=t1.id,
        team2_id=t2.id,
    )
    session.add(m)
    await session.flush()
    return m


async def commit_staged_job(
    session: AsyncSession, job: IngestionJob, allow_partial: bool = True
) -> dict[str, Any]:
    """Commit validated staging Parquet records into PostgreSQL and processed lakehouse."""
    if job.status in {"REJECTED", "QUARANTINED", "AWAITING_MAPPING", "PENDING"}:
        raise AppError(
            f"Cannot import job with status '{job.status}'. Resolve mapping or issues first.",
            code="JOB_NOT_READY_FOR_IMPORT",
            status_code=400,
        )
    if job.status == "PARTIAL" and not allow_partial:
        raise AppError(
            "Partial import blocked because allow_partial=false.",
            code="PARTIAL_IMPORT_DISALLOWED",
            status_code=400,
        )
    if job.status == "IMPORTED":
        raise AppError("This ingestion job has already been imported.", code="ALREADY_IMPORTED", status_code=409)

    if not job.staging_parquet_uri or not Path(job.staging_parquet_uri).exists():
        raise AppError("No validated staging data found for this job.", code="MISSING_STAGING_DATA", status_code=404)

    df = pd.read_parquet(job.staging_parquet_uri)
    if df.empty:
        raise AppError("Staged dataset contains zero valid rows.", code="EMPTY_STAGING_DATA", status_code=400)

    dataset_type = job.dataset_type
    committed = 0
    skipped = 0
    new_players = 0
    parquet_written: str | None = None

    if dataset_type == "competitions":
        for row in df.to_dict(orient="records"):
            name = _clean_str(row.get("name"))
            if not name:
                continue
            existing = (await session.execute(select(Competition).where(Competition.name == name))).scalar_one_or_none()
            if existing:
                skipped += 1
                continue
            session.add(
                Competition(
                    name=name,
                    format_code=(_clean_str(row.get("format_code")) or "T20").upper(),
                    competition_tier=_clean_str(row.get("competition_tier")) or "DOMESTIC",
                    country=_clean_str(row.get("country")),
                )
            )
            committed += 1

    elif dataset_type == "teams":
        for row in df.to_dict(orient="records"):
            name = _clean_str(row.get("canonical_name"))
            if not name:
                continue
            existing = (await session.execute(select(Team).where(Team.canonical_name == name))).scalar_one_or_none()
            if existing:
                skipped += 1
                continue
            session.add(
                Team(
                    canonical_name=name,
                    short_name=_clean_str(row.get("short_name")),
                    team_type=_clean_str(row.get("team_type")) or "FRANCHISE",
                )
            )
            committed += 1

    elif dataset_type == "players":
        for row in df.to_dict(orient="records"):
            name = _clean_str(row.get("canonical_name"))
            if not name:
                continue
            _, created = await _resolve_or_create_player(
                session,
                job.data_source_id,
                name,
                external_key=_clean_str(row.get("external_player_id")),
                extras=row,
            )
            if created:
                committed += 1
                new_players += 1
            else:
                skipped += 1

    elif dataset_type == "matches":
        for row in df.to_dict(orient="records"):
            mk = _clean_str(row.get("match_key"))
            if not mk:
                continue
            existing = (await session.execute(select(Match).where(Match.source_match_key == mk))).scalar_one_or_none()
            if existing:
                skipped += 1
                continue
            fmt = (_clean_str(row.get("format_code")) or "T20").upper()
            comp = await _get_or_create_competition(
                session, _clean_str(row.get("competition_name")) or "Unassigned Competition", format_code=fmt
            )
            season = await _get_or_create_season(
                session, comp.id, _clean_str(row.get("season_label")) or "Unknown"
            )
            t1 = await _get_or_create_team(session, _clean_str(row.get("team1_name")) or "Team 1")
            t2 = await _get_or_create_team(session, _clean_str(row.get("team2_name")) or "Team 2")
            w_name = _clean_str(row.get("winner_name"))
            winner = await _get_or_create_team(session, w_name) if w_name else None
            session.add(
                Match(
                    source_match_key=mk,
                    competition_id=comp.id,
                    season_id=season.id,
                    format_code=fmt,
                    match_date=_parse_date_safe(row.get("match_date")),
                    venue_name=_clean_str(row.get("venue_name")),
                    team1_id=t1.id,
                    team2_id=t2.id,
                    winner_team_id=winner.id if winner else None,
                    scheduled_legal_balls=int(row["scheduled_legal_balls"]) if pd.notna(row.get("scheduled_legal_balls")) else None,
                    is_dls_revised=bool(row.get("is_dls_revised") or False),
                )
            )
            committed += 1

    elif dataset_type == "innings":
        for row in df.to_dict(orient="records"):
            mk = _clean_str(row.get("match_key"))
            if not mk:
                continue
            bat_name = _clean_str(row.get("batting_team")) or "Team A"
            bowl_name = _clean_str(row.get("bowling_team")) or "Team B"
            m = await _get_or_create_match_stub(
                session, mk, "Imported Competition", "Unknown", "T20", date(2024, 1, 1), bat_name, bowl_name
            )
            inn_num = int(row["innings_number"])
            existing = (
                await session.execute(select(Innings).where(Innings.match_id == m.id, Innings.innings_number == inn_num))
            ).scalar_one_or_none()
            if existing:
                skipped += 1
                continue
            bat_t = await _get_or_create_team(session, bat_name)
            bowl_t = await _get_or_create_team(session, bowl_name)
            session.add(
                Innings(
                    match_id=m.id,
                    innings_number=inn_num,
                    batting_team_id=bat_t.id,
                    bowling_team_id=bowl_t.id,
                    target_runs=int(row["target_runs"]) if pd.notna(row.get("target_runs")) else None,
                    total_runs=int(row["innings_total"]),
                    wickets_lost=int(row["wickets_lost"]),
                    legal_balls=int(row["legal_balls"]),
                )
            )
            committed += 1

    elif dataset_type == "playing_xi":
        for row in df.to_dict(orient="records"):
            mk = _clean_str(row.get("match_key"))
            p_name = _clean_str(row.get("player_name"))
            t_name = _clean_str(row.get("team_name")) or "Unknown Team"
            if not mk or not p_name:
                continue
            m = await _get_or_create_match_stub(
                session, mk, "Imported Competition", "Unknown", "T20", date(2024, 1, 1), t_name, "Opponent TBD"
            )
            team = await _get_or_create_team(session, t_name)
            player, created = await _resolve_or_create_player(session, job.data_source_id, p_name)
            if created:
                new_players += 1
            existing = (
                await session.execute(
                    select(PlayerAppearance).where(
                        PlayerAppearance.match_id == m.id, PlayerAppearance.player_id == player.id
                    )
                )
            ).scalar_one_or_none()
            if existing:
                skipped += 1
                continue
            session.add(
                PlayerAppearance(
                    match_id=m.id,
                    team_id=team.id,
                    player_id=player.id,
                    is_captain=bool(row.get("is_captain") or False),
                    is_wicketkeeper=bool(row.get("is_wicketkeeper") or False),
                )
            )
            committed += 1

    elif dataset_type == "ball_by_ball":
        # Cache match/innings/player lookups across rows for throughput.
        innings_cache: dict[tuple[str, int], Innings] = {}
        player_cache: dict[str, Player] = {}

        async def _get_player(p_name: str) -> Player:
            nonlocal new_players
            if p_name not in player_cache:
                p, created = await _resolve_or_create_player(session, job.data_source_id, p_name)
                if created:
                    new_players += 1
                player_cache[p_name] = p
            return player_cache[p_name]

        for row in df.to_dict(orient="records"):
            mk = _clean_str(row.get("match_key"))
            if not mk:
                continue
            inn_num = int(row["innings_number"])
            cache_key = (mk, inn_num)
            if cache_key not in innings_cache:
                bat_name = _clean_str(row.get("batting_team")) or "Team A"
                bowl_name = _clean_str(row.get("bowling_team")) or "Team B"
                m = await _get_or_create_match_stub(
                    session,
                    mk,
                    _clean_str(row.get("competition_name")) or "Imported Competition",
                    _clean_str(row.get("season_label")) or "Unknown",
                    (_clean_str(row.get("format_code")) or "T20").upper(),
                    _parse_date_safe(row.get("match_date")),
                    bat_name,
                    bowl_name,
                )
                inn_obj = (
                    await session.execute(
                        select(Innings).where(Innings.match_id == m.id, Innings.innings_number == inn_num)
                    )
                ).scalar_one_or_none()
                if not inn_obj:
                    bat_t = await _get_or_create_team(session, bat_name)
                    bowl_t = await _get_or_create_team(session, bowl_name)
                    inn_obj = Innings(
                        match_id=m.id,
                        innings_number=inn_num,
                        batting_team_id=bat_t.id,
                        bowling_team_id=bowl_t.id,
                    )
                    session.add(inn_obj)
                    await session.flush()
                innings_cache[cache_key] = inn_obj

            inn_obj = innings_cache[cache_key]
            over_num = int(row["over_number"])
            ball_seq = int(row["ball_sequence"])
            existing_deliv = (
                await session.execute(
                    select(Delivery).where(
                        Delivery.innings_id == inn_obj.id,
                        Delivery.over_number == over_num,
                        Delivery.ball_sequence == ball_seq,
                    )
                )
            ).scalar_one_or_none()
            if existing_deliv:
                skipped += 1
                continue

            batter = await _get_player(_clean_str(row.get("batter_name")) or "Unknown Batter")
            bowler = await _get_player(_clean_str(row.get("bowler_name")) or "Unknown Bowler")
            ns_name = _clean_str(row.get("non_striker_name"))
            non_striker = await _get_player(ns_name) if ns_name else None
            out_name = _clean_str(row.get("dismissed_player_name"))
            dismissed_p = await _get_player(out_name) if out_name else None

            t_runs = int(row["total_runs"])
            is_legal = bool(row.get("is_legal_ball", True))
            is_wicket = bool(row.get("is_wicket", False))

            session.add(
                Delivery(
                    innings_id=inn_obj.id,
                    over_number=over_num,
                    ball_sequence=ball_seq,
                    batter_id=batter.id,
                    non_striker_id=non_striker.id if non_striker else None,
                    bowler_id=bowler.id,
                    batter_runs=int(row["batter_runs"]),
                    extra_runs=int(row["extra_runs"]),
                    total_runs=t_runs,
                    extra_type=_clean_str(row.get("extra_type")),
                    is_legal_ball=is_legal,
                    is_wicket=is_wicket,
                    dismissal_kind=_clean_str(row.get("dismissal_kind")),
                    dismissed_player_id=dismissed_p.id if dismissed_p else None,
                )
            )
            inn_obj.total_runs += t_runs
            if is_legal:
                inn_obj.legal_balls += 1
            if is_wicket:
                inn_obj.wickets_lost += 1
            committed += 1

        settings = get_settings()
        processed_dir = Path(settings.parquet_dir) / "ball_by_ball"
        processed_dir.mkdir(parents=True, exist_ok=True)
        out_parquet = processed_dir / f"job_{job.id}.parquet"
        df.to_parquet(out_parquet, index=False)
        parquet_written = str(out_parquet)

    elif dataset_type == "scorecards":
        for row in df.to_dict(orient="records"):
            mk = _clean_str(row.get("match_key"))
            p_name = _clean_str(row.get("player_name"))
            if not mk or not p_name:
                continue
            m = await _get_or_create_match_stub(
                session, mk, "Imported Competition", "Unknown", "T20", date(2024, 1, 1), "Team A", "Team B"
            )
            player, created = await _resolve_or_create_player(session, job.data_source_id, p_name)
            if created:
                new_players += 1
            inn_num = int(row["innings_number"])
            disc = str(row["discipline"]).upper()
            existing = (
                await session.execute(
                    select(ScorecardEntry).where(
                        ScorecardEntry.match_id == m.id,
                        ScorecardEntry.innings_number == inn_num,
                        ScorecardEntry.player_id == player.id,
                        ScorecardEntry.discipline == disc,
                    )
                )
            ).scalar_one_or_none()
            if existing:
                skipped += 1
                continue
            session.add(
                ScorecardEntry(
                    match_id=m.id,
                    innings_number=inn_num,
                    player_id=player.id,
                    discipline=disc,
                    runs=int(row["runs"]),
                    balls=int(row["balls"]),
                    wickets=int(row.get("wickets") or 0),
                    innings_total=int(row["innings_total"]) if pd.notna(row.get("innings_total")) else None,
                    ingestion_job_id=job.id,
                )
            )
            committed += 1

    elif dataset_type == "player_statistics":
        for row in df.to_dict(orient="records"):
            p_name = _clean_str(row.get("player_name"))
            if not p_name:
                continue
            player, created = await _resolve_or_create_player(session, job.data_source_id, p_name)
            if created:
                new_players += 1
            fmt = (_clean_str(row.get("format_code")) or "T20").upper()
            comp_name = _clean_str(row.get("competition_name")) or "Unknown"
            season_lbl = _clean_str(row.get("season_label")) or "Unknown"
            existing = (
                await session.execute(
                    select(PlayerStatRecord).where(
                        PlayerStatRecord.player_id == player.id,
                        PlayerStatRecord.format_code == fmt,
                        PlayerStatRecord.competition_name == comp_name,
                        PlayerStatRecord.season_label == season_lbl,
                    )
                )
            ).scalar_one_or_none()
            if existing:
                skipped += 1
                continue
            session.add(
                PlayerStatRecord(
                    player_id=player.id,
                    format_code=fmt,
                    competition_name=comp_name,
                    season_label=season_lbl,
                    matches_played=int(row["matches_played"]),
                    runs_scored=int(row.get("runs_scored") or 0),
                    wickets_taken=int(row.get("wickets_taken") or 0),
                    batting_average=float(row["batting_average"]) if pd.notna(row.get("batting_average")) else None,
                    strike_rate=float(row["strike_rate"]) if pd.notna(row.get("strike_rate")) else None,
                    economy_rate=float(row["economy_rate"]) if pd.notna(row.get("economy_rate")) else None,
                    ingestion_job_id=job.id,
                )
            )
            committed += 1

    elif dataset_type == "auction_lists":
        for row in df.to_dict(orient="records"):
            comp_name = _clean_str(row.get("competition_name")) or "IPL"
            season_lbl = _clean_str(row.get("season_label")) or "2025"
            p_name = _clean_str(row.get("player_name"))
            if not p_name:
                continue
            existing = (
                await session.execute(
                    select(AuctionCandidate).where(
                        AuctionCandidate.competition_name == comp_name,
                        AuctionCandidate.season_label == season_lbl,
                        AuctionCandidate.player_name == p_name,
                    )
                )
            ).scalar_one_or_none()
            if existing:
                skipped += 1
                continue
            player = (
                await session.execute(select(Player).where(Player.canonical_name == p_name))
            ).scalar_one_or_none()
            session.add(
                AuctionCandidate(
                    competition_name=comp_name,
                    season_label=season_lbl,
                    player_id=player.id if player else None,
                    player_name=p_name,
                    country=_clean_str(row.get("country")),
                    registered_role=_clean_str(row.get("registered_role")),
                    base_price=float(row["base_price"]) if pd.notna(row.get("base_price")) else None,
                    currency=_clean_str(row.get("currency")) or "INR",
                    is_overseas=bool(row.get("is_overseas") or False),
                    capped_status=_clean_str(row.get("capped_status")),
                    ingestion_job_id=job.id,
                )
            )
            committed += 1

    job.status = "IMPORTED"
    job.confirmed_at = datetime.now(timezone.utc)
    job.records_duplicate = (job.records_duplicate or 0) + skipped
    await session.commit()

    return {
        "job_id": job.id,
        "status": job.status,
        "committed_records": committed,
        "skipped_duplicates": skipped,
        "unmatched_players": new_players,
        "unmatched_teams": job.unmatched_teams or 0,
        "parquet_written": parquet_written,
        "message": f"Imported {committed} validated record(s) into canonical storage ({skipped} duplicate(s) skipped).",
    }
