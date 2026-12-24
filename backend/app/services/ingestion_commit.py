"""Commits validated staged records into canonical PostgreSQL tables and Parquet lakehouse."""

import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow.parquet as pq
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import (
    AuctionCandidate,
    Competition,
    CompetitionTeamMapping,
    Delivery,
    Dismissal,
    IngestionJob,
    Innings,
    Match,
    MatchTeam,
    Player,
    PlayerAppearance,
    PlayerStatRecord,
    Scorecard,
    ScorecardEntry,
    Season,
    Team,
    Venue,
)
from app.services.cricket_formats import is_bowler_credited_wicket, normalize_format_code
from app.services.derived_state_pipeline import compute_and_store_match_states
from app.services.identity_resolution import normalize_entity_name, resolve_player_identity
from app.services.reconciliation import rebuild_player_match_stats

BULK_BATCH_SIZE = 1000
TRANSFORMATION_VERSION = "3.0"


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
    session: AsyncSession,
    name: str,
    format_code: str = "T20",
    tier: str = "DOMESTIC",
    country: str | None = None,
    source_id: uuid.UUID | None = None,
    job_id: uuid.UUID | None = None,
    validation_status: str = "VALIDATED",
) -> Competition:
    existing = (
        await session.execute(select(Competition).where(Competition.name == name))
    ).scalar_one_or_none()
    if existing:
        return existing
    comp = Competition(
        name=name,
        format_code=normalize_format_code(format_code),
        competition_tier=tier,
        country=country,
        source_id=source_id,
        ingestion_job_id=job_id,
        transformation_version=TRANSFORMATION_VERSION,
        validation_status=validation_status,
    )
    session.add(comp)
    await session.flush()
    return comp


async def _get_or_create_season(
    session: AsyncSession, competition_id: uuid.UUID, label: str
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
    session: AsyncSession,
    name: str,
    short_name: str | None = None,
    team_type: str = "FRANCHISE",
    source_id: uuid.UUID | None = None,
    job_id: uuid.UUID | None = None,
) -> Team:
    norm = normalize_entity_name(name)
    existing = (
        await session.execute(
            select(Team).where((Team.canonical_name == name) | (Team.normalized_name == norm))
        )
    ).scalar_one_or_none()
    if existing:
        return existing
    team = Team(
        canonical_name=name,
        normalized_name=norm,
        short_name=short_name,
        team_type=team_type,
        source_id=source_id,
        ingestion_job_id=job_id,
    )
    session.add(team)
    await session.flush()
    return team


async def _get_or_create_venue(
    session: AsyncSession,
    venue_name: str | None,
    city: str | None = None,
    country: str | None = None,
    source_id: uuid.UUID | None = None,
    job_id: uuid.UUID | None = None,
) -> Venue | None:
    if not venue_name:
        return None
    norm = normalize_entity_name(venue_name)
    existing = (
        await session.execute(select(Venue).where(Venue.normalized_name == norm))
    ).scalar_one_or_none()
    if existing:
        return existing
    v = Venue(
        canonical_name=venue_name,
        normalized_name=norm,
        city=city,
        country=country,
        source_id=source_id,
        ingestion_job_id=job_id,
    )
    session.add(v)
    await session.flush()
    return v


async def _ensure_comp_team_and_match_teams(
    session: AsyncSession,
    match: Match,
    comp: Competition,
    season: Season,
    t1: Team,
    t2: Team,
    winner_id: uuid.UUID | None,
    source_id: uuid.UUID | None,
    job_id: uuid.UUID | None,
) -> None:
    for team_obj in (t1, t2):
        exists_ct = (
            await session.execute(
                select(CompetitionTeamMapping).where(
                    CompetitionTeamMapping.competition_id == comp.id,
                    CompetitionTeamMapping.season_id == season.id,
                    CompetitionTeamMapping.team_id == team_obj.id,
                )
            )
        ).scalar_one_or_none()
        if not exists_ct:
            session.add(
                CompetitionTeamMapping(
                    competition_id=comp.id,
                    season_id=season.id,
                    team_id=team_obj.id,
                    source_id=source_id,
                    ingestion_job_id=job_id,
                )
            )

    for slot, team_obj in ((1, t1), (2, t2)):
        exists_mt = (
            await session.execute(
                select(MatchTeam).where(
                    MatchTeam.match_id == match.id, MatchTeam.team_id == team_obj.id
                )
            )
        ).scalar_one_or_none()
        if not exists_mt:
            session.add(
                MatchTeam(
                    match_id=match.id,
                    team_id=team_obj.id,
                    team_slot=slot,
                    is_winner=(winner_id == team_obj.id) if winner_id else False,
                    is_toss_winner=False,
                )
            )


async def _get_or_create_match_stub(
    session: AsyncSession,
    match_key: str,
    competition_name: str,
    season_label: str,
    format_code: str,
    match_date: date,
    team1_name: str,
    team2_name: str,
    venue_name: str | None = None,
    source_id: uuid.UUID | None = None,
    job_id: uuid.UUID | None = None,
    validation_status: str = "VALIDATED",
) -> Match:
    existing = (
        await session.execute(select(Match).where(Match.source_match_key == match_key))
    ).scalar_one_or_none()
    if existing:
        return existing

    fmt = normalize_format_code(format_code)
    comp = await _get_or_create_competition(
        session,
        competition_name,
        format_code=fmt,
        source_id=source_id,
        job_id=job_id,
        validation_status=validation_status,
    )
    season = await _get_or_create_season(session, comp.id, season_label)
    t1 = await _get_or_create_team(session, team1_name, source_id=source_id, job_id=job_id)
    t2 = await _get_or_create_team(session, team2_name, source_id=source_id, job_id=job_id)
    venue = await _get_or_create_venue(session, venue_name, source_id=source_id, job_id=job_id)

    m = Match(
        source_match_key=match_key,
        competition_id=comp.id,
        season_id=season.id,
        format_code=fmt,
        match_date=match_date,
        venue_id=venue.id if venue else None,
        venue_name=venue_name,
        team1_id=t1.id,
        team2_id=t2.id,
        source_id=source_id,
        ingestion_job_id=job_id,
        original_record_ref=match_key,
        transformation_version=TRANSFORMATION_VERSION,
        validation_status=validation_status,
    )
    session.add(m)
    await session.flush()
    await _ensure_comp_team_and_match_teams(session, m, comp, season, t1, t2, None, source_id, job_id)
    return m


async def commit_staged_job(
    session: AsyncSession, job: IngestionJob, allow_partial: bool = True
) -> dict[str, Any]:
    """Commit validated staging Parquet records in bounded batches with full provenance."""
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

    dataset_type = job.dataset_type
    validation_status = job.status
    committed = 0
    skipped = 0
    new_players = 0
    queued_ambiguous = 0
    parquet_written: str | None = None

    player_cache: dict[tuple[str, str | None], Player] = {}

    async def _resolve_player_cached(
        raw_name: str, external_id: str | None = None, extras: dict[str, Any] | None = None
    ) -> tuple[Player, bool]:
        nonlocal new_players, queued_ambiguous
        cache_key = (raw_name.strip().lower(), (external_id or "").strip() or None)
        if cache_key in player_cache and not extras:
            return player_cache[cache_key], False
        res = await resolve_player_identity(
            session=session,
            data_source_id=job.data_source_id,
            raw_name=raw_name,
            external_id=external_id,
            attributes=extras,
            ingestion_job_id=job.id,
        )
        player_cache[cache_key] = res.player
        if res.was_created:
            new_players += 1
        if res.queued_for_review:
            queued_ambiguous += 1
        return res.player, res.was_created

    if dataset_type == "ball_by_ball":
        # Stream staged Parquet in bounded batches instead of loading an entire large dataset into memory.
        pq_file = pq.ParquetFile(job.staging_parquet_uri)
        innings_cache: dict[tuple[str, int], Innings] = {}
        existing_deliv_keys: dict[uuid.UUID, set[tuple[int, int]]] = {}
        touched_match_ids: set[uuid.UUID] = set()
        innings_legal_counter: dict[uuid.UUID, int] = {}

        settings = get_settings()
        processed_dir = Path(settings.parquet_dir) / "ball_by_ball"
        processed_dir.mkdir(parents=True, exist_ok=True)
        out_parquet = processed_dir / f"job_{job.id}.parquet"

        parquet_writer: pq.ParquetWriter | None = None
        try:
            for batch in pq_file.iter_batches(batch_size=BULK_BATCH_SIZE):
                batch_df = batch.to_pandas()
                if parquet_writer is None:
                    parquet_writer = pq.ParquetWriter(out_parquet, batch.schema)
                parquet_writer.write_batch(batch)

                delivery_rows: list[dict[str, Any]] = []
                dismissal_drafts: list[dict[str, Any]] = []
                now_ts = datetime.now(timezone.utc)

                for idx, row in enumerate(batch_df.to_dict(orient="records")):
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
                            _clean_str(row.get("format_code")) or "T20",
                            _parse_date_safe(row.get("match_date")),
                            bat_name,
                            bowl_name,
                            venue_name=_clean_str(row.get("venue_name")),
                            source_id=job.data_source_id,
                            job_id=job.id,
                            validation_status=validation_status,
                        )
                        touched_match_ids.add(m.id)
                        inn_obj = (
                            await session.execute(
                                select(Innings).where(
                                    Innings.match_id == m.id, Innings.innings_number == inn_num
                                )
                            )
                        ).scalar_one_or_none()
                        if not inn_obj:
                            bat_t = await _get_or_create_team(
                                session, bat_name, source_id=job.data_source_id, job_id=job.id
                            )
                            bowl_t = await _get_or_create_team(
                                session, bowl_name, source_id=job.data_source_id, job_id=job.id
                            )
                            inn_obj = Innings(
                                match_id=m.id,
                                innings_number=inn_num,
                                batting_team_id=bat_t.id,
                                bowling_team_id=bowl_t.id,
                                source_id=job.data_source_id,
                                ingestion_job_id=job.id,
                                transformation_version=TRANSFORMATION_VERSION,
                                validation_status=validation_status,
                            )
                            session.add(inn_obj)
                            await session.flush()
                        innings_cache[cache_key] = inn_obj

                        # Preload existing keys for this innings in 1 query
                        existing_pairs = (
                            await session.execute(
                                select(Delivery.over_number, Delivery.ball_sequence).where(
                                    Delivery.innings_id == inn_obj.id
                                )
                            )
                        ).all()
                        existing_deliv_keys[inn_obj.id] = {(int(o), int(b)) for o, b in existing_pairs}
                        innings_legal_counter[inn_obj.id] = inn_obj.legal_balls

                    inn_obj = innings_cache[cache_key]
                    over_num = int(row["over_number"])
                    ball_seq = int(row["ball_sequence"])
                    key_set = existing_deliv_keys[inn_obj.id]

                    if (over_num, ball_seq) in key_set:
                        skipped += 1
                        continue
                    key_set.add((over_num, ball_seq))

                    batter, _ = await _resolve_player_cached(
                        _clean_str(row.get("batter_name")) or "Unknown Batter"
                    )
                    bowler, _ = await _resolve_player_cached(
                        _clean_str(row.get("bowler_name")) or "Unknown Bowler"
                    )
                    ns_name = _clean_str(row.get("non_striker_name"))
                    non_striker = (await _resolve_player_cached(ns_name))[0] if ns_name else None
                    out_name = _clean_str(row.get("dismissed_player_name"))
                    dismissed_p = (await _resolve_player_cached(out_name))[0] if out_name else None

                    t_runs = int(row["total_runs"])
                    p_runs = int(row.get("penalty_runs") or 0)
                    is_legal = bool(row.get("is_legal_ball", True))
                    is_wicket = bool(row.get("is_wicket", False))
                    dismissal_kind = _clean_str(row.get("dismissal_kind"))

                    if is_legal:
                        innings_legal_counter[inn_obj.id] += 1
                    legal_idx = innings_legal_counter[inn_obj.id] if is_legal else None

                    deliv_id = uuid.uuid4()
                    delivery_rows.append(
                        {
                            "id": deliv_id,
                            "created_at": now_ts,
                            "updated_at": now_ts,
                            "innings_id": inn_obj.id,
                            "over_number": over_num,
                            "ball_sequence": ball_seq,
                            "legal_ball_index": legal_idx,
                            "batter_id": batter.id,
                            "non_striker_id": non_striker.id if non_striker else None,
                            "bowler_id": bowler.id,
                            "batter_runs": int(row["batter_runs"]),
                            "extra_runs": int(row["extra_runs"]),
                            "penalty_runs": p_runs,
                            "total_runs": t_runs,
                            "extra_type": _clean_str(row.get("extra_type")),
                            "is_legal_ball": is_legal,
                            "is_wicket": is_wicket,
                            "dismissal_kind": dismissal_kind,
                            "dismissed_player_id": dismissed_p.id if dismissed_p else None,
                            "source_id": job.data_source_id,
                            "ingestion_job_id": job.id,
                            "original_record_ref": f"{mk}:{inn_num}:{over_num}.{ball_seq}",
                            "transformation_version": TRANSFORMATION_VERSION,
                            "validation_status": validation_status,
                        }
                    )

                    if is_wicket:
                        dismissal_drafts.append(
                            {
                                "id": uuid.uuid4(),
                                "created_at": now_ts,
                                "updated_at": now_ts,
                                "delivery_id": deliv_id,
                                "match_id": inn_obj.match_id,
                                "innings_id": inn_obj.id,
                                "dismissed_player_id": (dismissed_p.id if dismissed_p else batter.id),
                                "bowler_id": bowler.id,
                                "fielder_id": None,
                                "dismissal_kind": dismissal_kind or "unknown",
                                "is_bowler_wicket": is_bowler_credited_wicket(dismissal_kind),
                                "source_id": job.data_source_id,
                                "ingestion_job_id": job.id,
                            }
                        )

                    inn_obj.total_runs += t_runs
                    if is_legal:
                        inn_obj.legal_balls += 1
                    if is_wicket:
                        inn_obj.wickets_lost += 1
                    committed += 1

                if delivery_rows:
                    stmt = (
                        pg_insert(Delivery)
                        .values(delivery_rows)
                        .on_conflict_do_nothing(constraint="uq_deliveries_innings_seq")
                    )
                    await session.execute(stmt)
                if dismissal_drafts:
                    d_stmt = (
                        pg_insert(Dismissal)
                        .values(dismissal_drafts)
                        .on_conflict_do_nothing(constraint="uq_dismissals_delivery_id")
                    )
                    await session.execute(d_stmt)
                await session.flush()
        finally:
            if parquet_writer is not None:
                parquet_writer.close()

        for mid in touched_match_ids:
            await rebuild_player_match_stats(
                session, mid, source_id=job.data_source_id, ingestion_job_id=job.id
            )
            await compute_and_store_match_states(session, match_id=mid)
        parquet_written = str(out_parquet)

    else:
        df = pd.read_parquet(job.staging_parquet_uri)
        if df.empty:
            raise AppError("Staged dataset contains zero valid rows.", code="EMPTY_STAGING_DATA", status_code=400)

        if dataset_type == "competitions":
            for row in df.to_dict(orient="records"):
                name = _clean_str(row.get("name"))
                if not name:
                    continue
                existing = (
                    await session.execute(select(Competition).where(Competition.name == name))
                ).scalar_one_or_none()
                if existing:
                    skipped += 1
                    continue
                session.add(
                    Competition(
                        name=name,
                        format_code=normalize_format_code(_clean_str(row.get("format_code"))),
                        competition_tier=_clean_str(row.get("competition_tier")) or "DOMESTIC",
                        country=_clean_str(row.get("country")),
                        source_id=job.data_source_id,
                        ingestion_job_id=job.id,
                        transformation_version=TRANSFORMATION_VERSION,
                        validation_status=validation_status,
                    )
                )
                committed += 1

        elif dataset_type == "teams":
            for row in df.to_dict(orient="records"):
                name = _clean_str(row.get("canonical_name"))
                if not name:
                    continue
                norm = normalize_entity_name(name)
                existing = (
                    await session.execute(
                        select(Team).where((Team.canonical_name == name) | (Team.normalized_name == norm))
                    )
                ).scalar_one_or_none()
                if existing:
                    skipped += 1
                    continue
                session.add(
                    Team(
                        canonical_name=name,
                        normalized_name=norm,
                        short_name=_clean_str(row.get("short_name")),
                        team_type=_clean_str(row.get("team_type")) or "FRANCHISE",
                        source_id=job.data_source_id,
                        ingestion_job_id=job.id,
                    )
                )
                committed += 1

        elif dataset_type == "players":
            for row in df.to_dict(orient="records"):
                name = _clean_str(row.get("canonical_name"))
                if not name:
                    continue
                _, created = await _resolve_player_cached(
                    name, external_id=_clean_str(row.get("external_player_id")), extras=row
                )
                if created:
                    committed += 1
                else:
                    skipped += 1

        elif dataset_type == "matches":
            for row in df.to_dict(orient="records"):
                mk = _clean_str(row.get("match_key"))
                if not mk:
                    continue
                existing = (
                    await session.execute(select(Match).where(Match.source_match_key == mk))
                ).scalar_one_or_none()
                if existing:
                    skipped += 1
                    continue
                fmt = normalize_format_code(_clean_str(row.get("format_code")))
                comp = await _get_or_create_competition(
                    session,
                    _clean_str(row.get("competition_name")) or "Unassigned Competition",
                    format_code=fmt,
                    source_id=job.data_source_id,
                    job_id=job.id,
                    validation_status=validation_status,
                )
                season = await _get_or_create_season(
                    session, comp.id, _clean_str(row.get("season_label")) or "Unknown"
                )
                t1 = await _get_or_create_team(
                    session, _clean_str(row.get("team1_name")) or "Team 1", source_id=job.data_source_id, job_id=job.id
                )
                t2 = await _get_or_create_team(
                    session, _clean_str(row.get("team2_name")) or "Team 2", source_id=job.data_source_id, job_id=job.id
                )
                w_name = _clean_str(row.get("winner_name"))
                winner = (
                    await _get_or_create_team(session, w_name, source_id=job.data_source_id, job_id=job.id)
                    if w_name
                    else None
                )
                v_name = _clean_str(row.get("venue_name"))
                venue = await _get_or_create_venue(session, v_name, source_id=job.data_source_id, job_id=job.id)
                m = Match(
                    source_match_key=mk,
                    competition_id=comp.id,
                    season_id=season.id,
                    format_code=fmt,
                    match_date=_parse_date_safe(row.get("match_date")),
                    venue_id=venue.id if venue else None,
                    venue_name=v_name,
                    team1_id=t1.id,
                    team2_id=t2.id,
                    winner_team_id=winner.id if winner else None,
                    scheduled_legal_balls=int(row["scheduled_legal_balls"]) if pd.notna(row.get("scheduled_legal_balls")) else None,
                    is_dls_revised=bool(row.get("is_dls_revised") or False),
                    source_id=job.data_source_id,
                    ingestion_job_id=job.id,
                    original_record_ref=mk,
                    transformation_version=TRANSFORMATION_VERSION,
                    validation_status=validation_status,
                )
                session.add(m)
                await session.flush()
                await _ensure_comp_team_and_match_teams(
                    session, m, comp, season, t1, t2, winner.id if winner else None, job.data_source_id, job.id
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
                    session, mk, "Imported Competition", "Unknown", "T20", date(2024, 1, 1), bat_name, bowl_name,
                    source_id=job.data_source_id, job_id=job.id, validation_status=validation_status,
                )
                inn_num = int(row["innings_number"])
                existing = (
                    await session.execute(select(Innings).where(Innings.match_id == m.id, Innings.innings_number == inn_num))
                ).scalar_one_or_none()
                if existing:
                    skipped += 1
                    continue
                bat_t = await _get_or_create_team(session, bat_name, source_id=job.data_source_id, job_id=job.id)
                bowl_t = await _get_or_create_team(session, bowl_name, source_id=job.data_source_id, job_id=job.id)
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
                        source_id=job.data_source_id,
                        ingestion_job_id=job.id,
                        transformation_version=TRANSFORMATION_VERSION,
                        validation_status=validation_status,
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
                    session, mk, "Imported Competition", "Unknown", "T20", date(2024, 1, 1), t_name, "Opponent TBD",
                    source_id=job.data_source_id, job_id=job.id, validation_status=validation_status,
                )
                team = await _get_or_create_team(session, t_name, source_id=job.data_source_id, job_id=job.id)
                player, _ = await _resolve_player_cached(p_name)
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
                        source_id=job.data_source_id,
                        ingestion_job_id=job.id,
                    )
                )
                committed += 1

        elif dataset_type == "scorecards":
            for row in df.to_dict(orient="records"):
                mk = _clean_str(row.get("match_key"))
                p_name = _clean_str(row.get("player_name"))
                if not mk or not p_name:
                    continue
                m = await _get_or_create_match_stub(
                    session, mk, "Imported Competition", "Unknown", "T20", date(2024, 1, 1), "Team A", "Team B",
                    source_id=job.data_source_id, job_id=job.id, validation_status=validation_status,
                )
                player, _ = await _resolve_player_cached(p_name)
                inn_num = int(row["innings_number"])
                disc = str(row["discipline"]).upper()
                existing = (
                    await session.execute(
                        select(Scorecard).where(
                            Scorecard.match_id == m.id,
                            Scorecard.innings_number == inn_num,
                            Scorecard.player_id == player.id,
                            Scorecard.discipline == disc,
                        )
                    )
                ).scalar_one_or_none()
                if existing:
                    skipped += 1
                    continue
                session.add(
                    Scorecard(
                        match_id=m.id,
                        innings_number=inn_num,
                        player_id=player.id,
                        discipline=disc,
                        runs=int(row["runs"]),
                        balls=int(row["balls"]),
                        wickets=int(row.get("wickets") or 0),
                        innings_total=int(row["innings_total"]) if pd.notna(row.get("innings_total")) else None,
                        source_id=job.data_source_id,
                        ingestion_job_id=job.id,
                        transformation_version=TRANSFORMATION_VERSION,
                        validation_status=validation_status,
                    )
                )
                # Also write legacy ScorecardEntry for Phase 2 backwards compatibility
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
                player, _ = await _resolve_player_cached(p_name)
                fmt = normalize_format_code(_clean_str(row.get("format_code")))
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
                player, _ = await _resolve_player_cached(
                    p_name,
                    extras={
                        "country": row.get("country"),
                        "primary_role": row.get("registered_role"),
                    },
                )
                session.add(
                    AuctionCandidate(
                        competition_name=comp_name,
                        season_label=season_lbl,
                        player_id=player.id,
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
        "message": (
            f"Imported {committed} validated record(s) into canonical storage "
            f"({skipped} duplicate(s) skipped; {queued_ambiguous} ambiguous player(s) queued for review)."
        ),
    }
