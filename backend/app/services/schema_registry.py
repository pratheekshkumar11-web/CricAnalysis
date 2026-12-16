"""Canonical dataset schemas, synonym maps, and automatic schema detection."""

import re
from dataclasses import dataclass

import pandas as pd

from app.schemas.ingestion import (
    DatasetSchemaSpecOut,
    DetectedColumnSchema,
    DetectedSchemaSummary,
)


@dataclass(frozen=True)
class DatasetSpec:
    dataset_type: str
    label: str
    required_fields: tuple[str, ...]
    optional_fields: tuple[str, ...]
    field_descriptions: dict[str, str]
    synonyms: dict[str, tuple[str, ...]]


def _norm(col: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", col.strip().lower()).strip("_")


# Explicit semantic synonyms: batter_runs, extra_runs, total_runs, and innings_total NEVER overlap.
DATASET_SPECS: dict[str, DatasetSpec] = {
    "ball_by_ball": DatasetSpec(
        dataset_type="ball_by_ball",
        label="Ball-by-Ball Deliveries",
        required_fields=(
            "match_key",
            "innings_number",
            "over_number",
            "ball_sequence",
            "batter_name",
            "bowler_name",
            "batter_runs",
            "extra_runs",
            "total_runs",
        ),
        optional_fields=(
            "non_striker_name",
            "extra_type",
            "is_wicket",
            "dismissal_kind",
            "dismissed_player_name",
            "batting_team",
            "bowling_team",
            "innings_total",
            "match_date",
            "competition_name",
            "season_label",
            "format_code",
        ),
        field_descriptions={
            "match_key": "Unique source match identifier",
            "innings_number": "Innings index (1-4)",
            "over_number": "Over number (0-based or 1-based integer)",
            "ball_sequence": "Ball number within over",
            "batter_name": "Striker name or identifier",
            "bowler_name": "Bowler name or identifier",
            "batter_runs": "Runs scored strictly off the bat (NOT total delivery runs)",
            "extra_runs": "Extras conceded on the delivery",
            "total_runs": "Total runs on the delivery (batter_runs + extra_runs)",
            "innings_total": "Declared/reconciled innings total (distinct from delivery runs)",
        },
        synonyms={
            "match_key": ("match_id", "match_key", "game_id", "id"),
            "innings_number": ("innings", "inning", "innings_no", "innings_number"),
            "over_number": ("over", "over_no", "over_number", "overs"),
            "ball_sequence": ("ball", "ball_no", "ball_in_over", "ball_sequence", "delivery_no"),
            "batter_name": ("batter", "batsman", "batter_name", "striker", "batsman_name"),
            "non_striker_name": ("non_striker", "non_striker_name", "nonstriker"),
            "bowler_name": ("bowler", "bowler_name"),
            "batter_runs": ("batter_runs", "batsman_runs", "runs_off_bat", "bat_runs"),
            "extra_runs": ("extra_runs", "extras", "extras_runs"),
            "total_runs": ("total_runs", "delivery_runs", "runs_total", "total_delivery_runs"),
            "extra_type": ("extra_type", "extras_type", "wide_or_noball"),
            "is_wicket": ("is_wicket", "wicket", "is_out"),
            "dismissal_kind": ("dismissal_kind", "wicket_type", "dismissal_type", "kind"),
            "dismissed_player_name": ("player_dismissed", "dismissed_player", "dismissed_player_name"),
            "batting_team": ("batting_team", "bat_team"),
            "bowling_team": ("bowling_team", "bowl_team"),
            "innings_total": ("innings_total", "team_total", "inning_total"),
            "match_date": ("match_date", "date"),
            "competition_name": ("competition", "competition_name", "league", "tournament"),
            "season_label": ("season", "season_label", "year"),
            "format_code": ("format", "format_code", "match_type"),
        },
    ),
    "matches": DatasetSpec(
        dataset_type="matches",
        label="Matches",
        required_fields=(
            "match_key",
            "competition_name",
            "season_label",
            "format_code",
            "match_date",
            "team1_name",
            "team2_name",
        ),
        optional_fields=(
            "venue_name",
            "winner_name",
            "scheduled_legal_balls",
            "is_dls_revised",
        ),
        field_descriptions={
            "match_key": "Unique source match identifier",
            "competition_name": "Competition/league name (e.g., IPL)",
            "season_label": "Season label (e.g., 2024)",
            "format_code": "Format code (T20, ODI, TEST, HUNDRED, T10, LIST_A, FC)",
            "match_date": "Match date (YYYY-MM-DD)",
            "team1_name": "First team name",
            "team2_name": "Second team name",
        },
        synonyms={
            "match_key": ("match_id", "match_key", "id"),
            "competition_name": ("competition", "competition_name", "league", "event", "tournament"),
            "season_label": ("season", "season_label", "year"),
            "format_code": ("format", "format_code", "match_type"),
            "match_date": ("match_date", "date", "start_date"),
            "team1_name": ("team1", "team1_name", "home_team", "team_a"),
            "team2_name": ("team2", "team2_name", "away_team", "team_b"),
            "venue_name": ("venue", "venue_name", "stadium", "ground"),
            "winner_name": ("winner", "winner_name", "winning_team"),
            "scheduled_legal_balls": ("scheduled_legal_balls", "scheduled_balls"),
            "is_dls_revised": ("is_dls_revised", "dls", "duckworth_lewis"),
        },
    ),
    "players": DatasetSpec(
        dataset_type="players",
        label="Players",
        required_fields=("canonical_name",),
        optional_fields=(
            "external_player_id",
            "country",
            "date_of_birth",
            "batting_style",
            "bowling_style",
            "primary_role",
            "is_wicketkeeper",
        ),
        field_descriptions={
            "canonical_name": "Player full name",
            "country": "National eligibility/country",
            "date_of_birth": "Date of birth (YYYY-MM-DD)",
            "batting_style": "Left-hand or Right-hand bat",
            "bowling_style": "Pace/Spin bowling style",
            "primary_role": "Batter, Bowler, All-rounder, Wicketkeeper",
        },
        synonyms={
            "canonical_name": ("player_name", "canonical_name", "full_name", "name", "player"),
            "external_player_id": ("player_id", "external_player_id", "cricsheet_id", "key_cricinfo"),
            "country": ("country", "nationality"),
            "date_of_birth": ("date_of_birth", "dob", "birth_date"),
            "batting_style": ("batting_style", "bat_style", "batting_hand"),
            "bowling_style": ("bowling_style", "bowl_style"),
            "primary_role": ("primary_role", "role", "playing_role"),
            "is_wicketkeeper": ("is_wicketkeeper", "wicketkeeper", "is_wk"),
        },
    ),
    "teams": DatasetSpec(
        dataset_type="teams",
        label="Teams",
        required_fields=("canonical_name",),
        optional_fields=("short_name", "team_type"),
        field_descriptions={
            "canonical_name": "Official team name",
            "short_name": "Team abbreviation (e.g., CSK, MI)",
            "team_type": "FRANCHISE, INTERNATIONAL, or DOMESTIC",
        },
        synonyms={
            "canonical_name": ("team_name", "canonical_name", "team"),
            "short_name": ("short_name", "team_code", "abbr"),
            "team_type": ("team_type", "category"),
        },
    ),
    "competitions": DatasetSpec(
        dataset_type="competitions",
        label="Competitions",
        required_fields=("name", "format_code"),
        optional_fields=("competition_tier", "country"),
        field_descriptions={
            "name": "Competition name (e.g., Indian Premier League)",
            "format_code": "Underlying format (T20, ODI, TEST, HUNDRED, etc.)",
            "competition_tier": "Tier such as IPL, INTL_FULL, DOMESTIC",
        },
        synonyms={
            "name": ("competition_name", "name", "competition", "league"),
            "format_code": ("format_code", "format"),
            "competition_tier": ("competition_tier", "tier"),
            "country": ("country", "host_country"),
        },
    ),
    "innings": DatasetSpec(
        dataset_type="innings",
        label="Innings",
        required_fields=(
            "match_key",
            "innings_number",
            "batting_team",
            "bowling_team",
            "innings_total",
            "wickets_lost",
            "legal_balls",
        ),
        optional_fields=("target_runs",),
        field_descriptions={
            "match_key": "Match identifier",
            "innings_number": "Innings number (1-4)",
            "innings_total": "Total innings runs scored",
            "wickets_lost": "Total wickets fallen in innings",
            "legal_balls": "Total legal balls bowled",
        },
        synonyms={
            "match_key": ("match_id", "match_key"),
            "innings_number": ("innings_number", "innings", "inning"),
            "batting_team": ("batting_team", "bat_team"),
            "bowling_team": ("bowling_team", "bowl_team"),
            "innings_total": ("innings_total", "total_runs_innings", "score", "team_total"),
            "wickets_lost": ("wickets_lost", "wickets"),
            "legal_balls": ("legal_balls", "balls_bowled"),
            "target_runs": ("target_runs", "target"),
        },
    ),
    "playing_xi": DatasetSpec(
        dataset_type="playing_xi",
        label="Playing XI",
        required_fields=("match_key", "team_name", "player_name"),
        optional_fields=("is_captain", "is_wicketkeeper"),
        field_descriptions={
            "match_key": "Match identifier",
            "team_name": "Team name",
            "player_name": "Player in Playing XI",
        },
        synonyms={
            "match_key": ("match_id", "match_key"),
            "team_name": ("team_name", "team"),
            "player_name": ("player_name", "player"),
            "is_captain": ("is_captain", "captain"),
            "is_wicketkeeper": ("is_wicketkeeper", "wicketkeeper", "keeper"),
        },
    ),
    "scorecards": DatasetSpec(
        dataset_type="scorecards",
        label="Scorecards",
        required_fields=(
            "match_key",
            "innings_number",
            "player_name",
            "discipline",
            "runs",
            "balls",
        ),
        optional_fields=("wickets", "innings_total"),
        field_descriptions={
            "match_key": "Match identifier",
            "innings_number": "Innings number (1-4)",
            "player_name": "Batter or bowler name",
            "discipline": "BATTING or BOWLING",
            "runs": "Runs scored (batting) or conceded (bowling)",
            "balls": "Balls faced or bowled",
            "innings_total": "Innings total for reconciliation checks",
        },
        synonyms={
            "match_key": ("match_id", "match_key"),
            "innings_number": ("innings_number", "innings"),
            "player_name": ("player_name", "player"),
            "discipline": ("discipline", "card_type"),
            "runs": ("runs", "scorecard_runs"),
            "balls": ("balls", "balls_faced_or_bowled"),
            "wickets": ("wickets", "wickets_taken"),
            "innings_total": ("innings_total", "team_total"),
        },
    ),
    "player_statistics": DatasetSpec(
        dataset_type="player_statistics",
        label="Player Statistics",
        required_fields=(
            "player_name",
            "format_code",
            "competition_name",
            "season_label",
            "matches_played",
        ),
        optional_fields=(
            "runs_scored",
            "wickets_taken",
            "batting_average",
            "strike_rate",
            "economy_rate",
        ),
        field_descriptions={
            "player_name": "Player name",
            "format_code": "Format code",
            "competition_name": "Competition name",
            "season_label": "Season label",
            "matches_played": "Matches count",
        },
        synonyms={
            "player_name": ("player_name", "player"),
            "format_code": ("format_code", "format"),
            "competition_name": ("competition_name", "competition"),
            "season_label": ("season_label", "season"),
            "matches_played": ("matches_played", "matches"),
            "runs_scored": ("runs_scored", "runs"),
            "wickets_taken": ("wickets_taken", "wickets"),
            "batting_average": ("batting_average", "average", "bat_avg"),
            "strike_rate": ("strike_rate", "sr"),
            "economy_rate": ("economy_rate", "economy"),
        },
    ),
    "auction_lists": DatasetSpec(
        dataset_type="auction_lists",
        label="Auction Lists",
        required_fields=(
            "competition_name",
            "season_label",
            "player_name",
            "base_price",
        ),
        optional_fields=(
            "country",
            "registered_role",
            "currency",
            "is_overseas",
            "capped_status",
        ),
        field_descriptions={
            "competition_name": "Auction competition (e.g., IPL)",
            "season_label": "Auction season (e.g., 2025)",
            "player_name": "Registered player name",
            "base_price": "Official reserve/base price",
        },
        synonyms={
            "competition_name": ("competition_name", "competition", "league"),
            "season_label": ("season_label", "season", "auction_year"),
            "player_name": ("player_name", "player", "name"),
            "base_price": ("base_price", "reserve_price", "base_price_lakhs"),
            "country": ("country", "nationality"),
            "registered_role": ("registered_role", "role", "specialism"),
            "currency": ("currency",),
            "is_overseas": ("is_overseas", "overseas"),
            "capped_status": ("capped_status", "capped_uncapped"),
        },
    ),
}


def list_schema_specs() -> list[DatasetSchemaSpecOut]:
    """Return canonical schema specifications for all 10 dataset types."""
    return [
        DatasetSchemaSpecOut(
            dataset_type=spec.dataset_type,
            label=spec.label,
            required_fields=list(spec.required_fields),
            optional_fields=list(spec.optional_fields),
            field_descriptions=spec.field_descriptions,
        )
        for spec in DATASET_SPECS.values()
    ]


def _suggest_mapping_for_spec(
    columns: list[str], spec: DatasetSpec
) -> tuple[dict[str, tuple[str, str]], float]:
    """Map source columns to canonical fields for a given DatasetSpec without collisions."""
    mapped: dict[str, tuple[str, str]] = {}
    used_canonicals: set[str] = set()

    # Exact canonical name matches first (high confidence), then synonym matches (medium/high).
    for col in columns:
        norm_col = _norm(col)
        all_fields = spec.required_fields + spec.optional_fields
        if norm_col in all_fields and norm_col not in used_canonicals:
            mapped[col] = (norm_col, "high")
            used_canonicals.add(norm_col)

    for col in columns:
        if col in mapped:
            continue
        norm_col = _norm(col)
        for canonical, aliases in spec.synonyms.items():
            if canonical in used_canonicals:
                continue
            if norm_col == aliases[0] or norm_col in aliases:
                confidence = "high" if norm_col == canonical else "medium"
                mapped[col] = (canonical, confidence)
                used_canonicals.add(canonical)
                break

    req_hits = sum(1 for req in spec.required_fields if req in used_canonicals)
    req_ratio = req_hits / max(len(spec.required_fields), 1)
    opt_hits = sum(1 for opt in spec.optional_fields if opt in used_canonicals)
    score = round(req_ratio * 0.8 + min(opt_hits / 4.0, 1.0) * 0.2, 4)
    return mapped, score


def detect_dataset_schema(
    df: pd.DataFrame,
    forced_dataset_type: str | None = None,
    explicit_mapping: dict[str, str] | None = None,
) -> DetectedSchemaSummary:
    """Inspect columns/samples to detect dataset type and propose canonical mappings."""
    cols = [str(c) for c in df.columns]
    candidate_scores: dict[str, float] = {}
    best_type: str | None = None
    best_score = -1.0
    best_mapping: dict[str, tuple[str, str]] = {}

    for dtype_key, spec in DATASET_SPECS.items():
        mapping, score = _suggest_mapping_for_spec(cols, spec)
        candidate_scores[dtype_key] = score
        if forced_dataset_type == dtype_key or (forced_dataset_type is None and score > best_score):
            best_score = score
            best_type = dtype_key
            best_mapping = mapping
            if forced_dataset_type == dtype_key:
                break

    if forced_dataset_type and forced_dataset_type in DATASET_SPECS:
        best_type = forced_dataset_type
        best_score = candidate_scores.get(forced_dataset_type, 0.0)

    # Apply explicit manual column mapping overrides where provided.
    effective_mapping = dict(best_mapping)
    if explicit_mapping:
        for src_col, target_canonical in explicit_mapping.items():
            if src_col in cols and target_canonical:
                effective_mapping[src_col] = (target_canonical, "high")

    detected_cols: list[DetectedColumnSchema] = []
    mapped_targets = {v[0] for v in effective_mapping.values()}
    for col in cols:
        series = df[col].dropna()
        samples = [str(val)[:80] for val in series.head(3).tolist()]
        inferred = str(df[col].dtype)
        suggestion = effective_mapping.get(col)
        detected_cols.append(
            DetectedColumnSchema(
                source_column=col,
                inferred_dtype=inferred,
                suggested_canonical=suggestion[0] if suggestion else None,
                confidence=suggestion[1] if suggestion else "unmapped",  # type: ignore[arg-type]
                sample_values=samples,
            )
        )

    missing_required: list[str] = []
    if best_type and best_type in DATASET_SPECS:
        req = DATASET_SPECS[best_type].required_fields
        missing_required = [field for field in req if field not in mapped_targets]

    requires_manual = bool(missing_required) or best_score < 0.65

    return DetectedSchemaSummary(
        detected_dataset_type=best_type,
        confidence_score=max(best_score, 0.0),
        requires_manual_mapping=requires_manual,
        missing_required_fields=missing_required,
        columns=detected_cols,
        candidate_scores=candidate_scores,
    )
