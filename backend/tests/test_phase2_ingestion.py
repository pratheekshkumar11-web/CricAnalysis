"""Unit and integration tests for Phase 2 ingestion, schema detection, validation, and security."""

import io
import json
import zipfile
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from app.core.exceptions import AppError
from app.services.ingestion_security import (
    extract_supported_from_zip,
    inspect_content_magic,
    sanitize_filename,
)
from app.services.schema_registry import detect_dataset_schema


def test_schema_detection_separates_run_semantics() -> None:
    df = pd.DataFrame(
        [
            {
                "match_id": "M1",
                "innings": 1,
                "over": 1,
                "ball": 1,
                "batsman": "Batter 1",
                "bowler": "Bowler 1",
                "batsman_runs": 4,
                "extras": 1,
                "total_runs": 5,
                "innings_total": 180,
            }
        ]
    )
    summary = detect_dataset_schema(df)
    assert summary.detected_dataset_type == "ball_by_ball"
    assert summary.requires_manual_mapping is False
    col_map = {c.source_column: c.suggested_canonical for c in summary.columns}
    assert col_map["batsman_runs"] == "batter_runs"
    assert col_map["extras"] == "extra_runs"
    assert col_map["total_runs"] == "total_runs"
    assert col_map["innings_total"] == "innings_total"


def test_schema_detection_flags_missing_required_columns() -> None:
    df = pd.DataFrame([{"mystery_col_1": "abc", "mystery_col_2": 123}])
    summary = detect_dataset_schema(df, forced_dataset_type="ball_by_ball")
    assert summary.requires_manual_mapping is True
    assert "batter_runs" in summary.missing_required_fields


def test_security_blocks_traversal_and_disguised_executables() -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("..\\..\\secret\\data.csv") == "data.csv"

    with pytest.raises(AppError) as exe_err:
        inspect_content_magic("fake.csv", b"MZ\x90\x00\x03\x00\x00\x00")
    assert exe_err.value.code == "SUSPICIOUS_FILE_CONTENT"

    with pytest.raises(AppError) as html_err:
        inspect_content_magic("bad.json", b"<script>alert(1)</script>")
    assert html_err.value.code == "SUSPICIOUS_HTML_PAYLOAD"


def test_security_blocks_zip_traversal() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../escape.csv", "a,b\n1,2\n")

    with pytest.raises(AppError) as zip_err:
        extract_supported_from_zip("bad.zip", buf.getvalue(), 10 * 1024 * 1024, 10)
    assert zip_err.value.code == "ARCHIVE_PATH_TRAVERSAL"


def test_xlsx_and_zip_magic_validation() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["player_name", "country", "primary_role"])
    ws.append(["Sample Player", "India", "Finisher"])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)
    xlsx_bytes = xlsx_buf.getvalue()

    assert "spreadsheetml" in inspect_content_magic("players.xlsx", xlsx_bytes)

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("players.xlsx", xlsx_bytes)
        zf.writestr("teams.csv", "team_name,short_name\nSample Team,ST\n")

    extracted = extract_supported_from_zip("bundle.zip", zip_buf.getvalue(), 10 * 1024 * 1024, 10)
    assert len(extracted) == 2
    assert {item[0] for item in extracted} == {"players.xlsx", "teams.csv"}


@pytest.mark.asyncio
async def test_phase2_endpoints_reachable(async_client) -> None:
    schemas_res = await async_client.get("/api/v1/ingestion/schemas")
    assert schemas_res.status_code == 200
    types = {item["dataset_type"] for item in schemas_res.json()}
    assert {
        "competitions",
        "teams",
        "players",
        "matches",
        "innings",
        "ball_by_ball",
        "playing_xi",
        "scorecards",
        "player_statistics",
        "auction_lists",
    }.issubset(types)

    conn_res = await async_client.get("/api/v1/ingestion/connectors")
    assert conn_res.status_code == 200
    assert len(conn_res.json()) == 2
