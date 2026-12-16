"""Multi-format dataset parser for CSV, XLSX, and JSON (flat & Cricsheet-style)."""

import io
import json
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.exceptions import AppError


def _flatten_cricsheet_match_json(payload: dict[str, Any], fallback_name: str) -> pd.DataFrame:
    """Convert a Cricsheet-style nested match JSON into canonical ball-by-ball rows."""
    info = payload.get("info", {})
    innings_list = payload.get("innings", [])
    event_info = info.get("event", {}) if isinstance(info.get("event"), dict) else {}
    dates = info.get("dates", [])
    match_date = str(dates[0]) if isinstance(dates, list) and dates else None
    teams = info.get("teams", [])
    match_key = str(info.get("match_type_number") or Path(fallback_name).stem)

    rows: list[dict[str, Any]] = []
    for inn_idx, inn in enumerate(innings_list, start=1):
        batting_team = inn.get("team")
        bowling_team = None
        if isinstance(teams, list) and len(teams) == 2 and batting_team in teams:
            bowling_team = teams[1] if teams[0] == batting_team else teams[0]

        for over_obj in inn.get("overs", []):
            over_num = over_obj.get("over")
            for ball_idx, delivery in enumerate(over_obj.get("deliveries", []), start=1):
                runs_obj = delivery.get("runs", {})
                extras_obj = delivery.get("extras", {})
                extra_type = next(iter(extras_obj.keys()), None) if isinstance(extras_obj, dict) else None
                wickets = delivery.get("wickets", [])
                is_wicket = bool(wickets)
                dismissal_kind = wickets[0].get("kind") if is_wicket and isinstance(wickets[0], dict) else None
                player_out = (
                    wickets[0].get("player_out") if is_wicket and isinstance(wickets[0], dict) else None
                )
                rows.append(
                    {
                        "match_key": match_key,
                        "innings_number": inn_idx,
                        "over_number": over_num,
                        "ball_sequence": ball_idx,
                        "batter_name": delivery.get("batter") or delivery.get("batsman"),
                        "non_striker_name": delivery.get("non_striker"),
                        "bowler_name": delivery.get("bowler"),
                        "batter_runs": runs_obj.get("batter", runs_obj.get("batsman", 0)),
                        "extra_runs": runs_obj.get("extras", 0),
                        "total_runs": runs_obj.get("total", 0),
                        "extra_type": extra_type,
                        "is_wicket": is_wicket,
                        "dismissal_kind": dismissal_kind,
                        "dismissed_player_name": player_out,
                        "batting_team": batting_team,
                        "bowling_team": bowling_team,
                        "match_date": match_date,
                        "competition_name": event_info.get("name"),
                        "season_label": str(info.get("season") or ""),
                        "format_code": info.get("match_type"),
                    }
                )
    return pd.DataFrame(rows)


def parse_raw_payload(filename: str, payload: bytes) -> pd.DataFrame:
    """Parse raw CSV, XLSX, or JSON bytes into a Pandas DataFrame without mutating raw data."""
    ext = Path(filename).suffix.lower()

    try:
        if ext == ".csv":
            try:
                text = payload.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = payload.decode("latin-1")
            df = pd.read_csv(io.StringIO(text), keep_default_na=True)
        elif ext == ".xlsx":
            df = pd.read_excel(io.BytesIO(payload), engine="openpyxl")
        elif ext == ".json":
            try:
                decoded = payload.decode("utf-8-sig")
            except UnicodeDecodeError:
                decoded = payload.decode("latin-1")
            parsed = json.loads(decoded)
            if isinstance(parsed, list):
                df = pd.DataFrame(parsed)
            elif isinstance(parsed, dict):
                if "innings" in parsed and "info" in parsed:
                    df = _flatten_cricsheet_match_json(parsed, filename)
                else:
                    for key in ("records", "data", "rows", "items", "players", "matches"):
                        if key in parsed and isinstance(parsed[key], list):
                            df = pd.DataFrame(parsed[key])
                            break
                    else:
                        df = pd.DataFrame([parsed])
            else:
                raise AppError(
                    f"Unsupported JSON root structure in '{filename}'.",
                    code="INVALID_JSON_ROOT",
                    status_code=400,
                )
        else:
            raise AppError(
                f"Cannot parse extension '{ext}' directly.",
                code="UNSUPPORTED_FILE_TYPE",
                status_code=400,
            )
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            f"Failed to parse '{filename}': {type(exc).__name__}: {exc}",
            code="PARSE_ERROR",
            status_code=400,
        ) from exc

    if df.empty or len(df.columns) == 0:
        raise AppError(
            f"Dataset '{filename}' parsed with zero rows or zero columns.",
            code="EMPTY_DATASET",
            status_code=400,
        )

    # Normalize column headers to strings and strip leading/trailing whitespace.
    df.columns = [str(col).strip() for col in df.columns]
    return df


def build_preview_rows(df: pd.DataFrame, limit: int = 10) -> list[dict[str, Any]]:
    """Return JSON-safe preview rows for the UI."""
    sample = df.head(limit).copy()
    records: list[dict[str, Any]] = []
    for row in sample.to_dict(orient="records"):
        clean_row: dict[str, Any] = {}
        for key, val in row.items():
            if pd.isna(val):
                clean_row[str(key)] = None
            elif hasattr(val, "isoformat"):
                clean_row[str(key)] = val.isoformat()
            else:
                clean_row[str(key)] = val if isinstance(val, (int, float, bool, str)) else str(val)
        records.append(clean_row)
    return records
