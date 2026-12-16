"""Cricket format normalization and rules metadata (kept distinct from competition names)."""

FORMAT_ALIASES: dict[str, str] = {
    "T10": "T10",
    "T20": "T20",
    "T20I": "T20",
    "IT20": "T20",
    "TWENTY20": "T20",
    "HUNDRED": "HUNDRED",
    "THE HUNDRED": "HUNDRED",
    "THE_HUNDRED": "HUNDRED",
    "100": "HUNDRED",
    "ODI": "ODI",
    "ODM": "ODI",
    "ONE DAY": "ODI",
    "ONE-DAY": "ODI",
    "TEST": "TEST",
    "TEST MATCH": "TEST",
    "FC": "FC",
    "FIRST CLASS": "FC",
    "FIRST-CLASS": "FC",
    "FIRST_CLASS": "FC",
    "MDM": "FC",
    "LIST A": "LIST_A",
    "LIST-A": "LIST_A",
    "LIST_A": "LIST_A",
}

FORMAT_BALLS_PER_OVER: dict[str, int] = {
    "T10": 6,
    "T20": 6,
    "HUNDRED": 5,
    "ODI": 6,
    "TEST": 6,
    "FC": 6,
    "LIST_A": 6,
    "OTHER": 6,
}

NON_BOWLER_DISMISSALS: frozenset[str] = frozenset(
    {
        "run out",
        "retired hurt",
        "retired out",
        "obstructing the field",
        "timed out",
        "hit the ball twice",
        "handled the ball",
    }
)


def normalize_format_code(raw_format: str | None) -> str:
    """Map raw format string to canonical format code without conflating competition names."""
    if not raw_format:
        return "OTHER"
    cleaned = raw_format.strip().upper()
    return FORMAT_ALIASES.get(cleaned, "OTHER")


def is_bowler_credited_wicket(dismissal_kind: str | None) -> bool:
    """Return True only when the dismissal credits the bowler with a wicket."""
    if not dismissal_kind:
        return True
    return dismissal_kind.strip().lower() not in NON_BOWLER_DISMISSALS
