# Sample Test Fixtures (Phase 2 Ingestion Testing Only)

These files are synthetic test fixtures designed solely for testing Phase 2 CSV, XLSX, JSON, and ZIP upload, schema mapping, validation, quarantine, and error-report features. They do not represent production scouting analytics.

- `sample_valid_deliveries.csv` — Clean ball-by-ball CSV using `batsman_runs` (tests automatic mapping to `batter_runs`) and reconciled `innings_total`.
- `sample_mixed_deliveries.csv` — Mixed valid + invalid CSV (tests `PARTIAL` status, negative runs, duplicate delivery key, and `batter_runs + extra_runs != total_runs` quarantine).
- `sample_auction_candidates.json` — Sample auction registration JSON list.
