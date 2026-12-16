import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DataManagementWorkspace } from "@/components/DataManagementWorkspace";

describe("DataManagementWorkspace", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders upload area, connectors, and active job quality summary", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/ingestion/schemas")) {
        return new Response(
          JSON.stringify([
            {
              dataset_type: "ball_by_ball",
              label: "Ball-by-Ball Deliveries",
              required_fields: ["match_key", "batter_runs", "total_runs"],
              optional_fields: ["innings_total"],
              field_descriptions: {},
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/ingestion/sources")) {
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/ingestion/connectors")) {
        return new Response(
          JSON.stringify([
            {
              key: "cricsheet_archive",
              name: "Cricsheet Permitted Archive Connector",
              provider: "Cricsheet Open Data",
              configured: false,
              license_note: "Open data",
              configuration_hint: "Set CRICSHEET_ARCHIVE_BASE_URL",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/identity/queue")) {
        return new Response(
          JSON.stringify([
            {
              id: "q-1",
              data_source_id: "s-1",
              ingestion_job_id: "job-1",
              raw_name: "S. Batter",
              normalized_name: "s batter",
              external_key: "SRC_B_102",
              provisional_player_id: "p-prov",
              candidate_matches: [
                {
                  player_id: "p-1",
                  canonical_name: "Sample Batter A",
                  country: "India",
                  date_of_birth: "1998-05-12",
                  identity_status: "VERIFIED",
                },
              ],
              resolution_reason: "Abbreviation matches existing player without DOB confirmation.",
              status: "PENDING",
              resolved_player_id: null,
              created_at: new Date().toISOString(),
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/ingestion/jobs/job-1")) {
        return new Response(
          JSON.stringify({
            id: "job-1",
            batch_id: "b-1",
            data_source_id: "s-1",
            file_name: "sample_deliveries.csv",
            file_hash_sha256: "abcdef1234567890",
            file_size_bytes: 1024,
            detected_mime_type: "text/csv",
            dataset_type: "ball_by_ball",
            schema_version: "1.0",
            collection_date: null,
            status: "PARTIAL",
            records_total: 10,
            records_valid: 8,
            records_warning: 1,
            records_quarantined: 2,
            records_rejected: 0,
            records_duplicate: 1,
            unmatched_players: 3,
            unmatched_teams: 2,
            missing_match_records: 1,
            reconciliation_issues: 0,
            column_mapping: { batsman_runs: "batter_runs" },
            detected_schema: {
              detected_dataset_type: "ball_by_ball",
              confidence_score: 0.9,
              requires_manual_mapping: false,
              missing_required_fields: [],
              columns: [
                {
                  source_column: "batsman_runs",
                  inferred_dtype: "int64",
                  suggested_canonical: "batter_runs",
                  confidence: "medium",
                  sample_values: ["4", "6"],
                },
              ],
              candidate_scores: { ball_by_ball: 0.9 },
            },
            preview_rows: [{ batsman_runs: 4 }],
            quality_report: null,
            provenance_meta: null,
            error_summary: null,
            confirmed_at: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            issues: [],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(
        JSON.stringify([
          {
            id: "job-1",
            batch_id: "b-1",
            data_source_id: "s-1",
            file_name: "sample_deliveries.csv",
            file_hash_sha256: "abcdef1234567890",
            file_size_bytes: 1024,
            detected_mime_type: "text/csv",
            dataset_type: "ball_by_ball",
            schema_version: "1.0",
            collection_date: null,
            status: "PARTIAL",
            records_total: 10,
            records_valid: 8,
            records_warning: 1,
            records_quarantined: 2,
            records_rejected: 0,
            records_duplicate: 1,
            unmatched_players: 3,
            unmatched_teams: 2,
            missing_match_records: 1,
            reconciliation_issues: 0,
            column_mapping: {},
            detected_schema: null,
            preview_rows: null,
            quality_report: null,
            provenance_meta: null,
            error_summary: null,
            confirmed_at: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    });

    vi.stubGlobal("fetch", fetchMock);
    render(<DataManagementWorkspace />);

    await waitFor(() => {
      expect(screen.getByText("Data Management")).toBeInTheDocument();
      expect(screen.getByText("Inspecting: sample_deliveries.csv")).toBeInTheDocument();
      expect(screen.getByText("Confirm & Import (8 Valid Rows)")).toBeInTheDocument();
      expect(screen.getByText("Cricsheet Permitted Archive Connector")).toBeInTheDocument();
      expect(screen.getByText("S. Batter")).toBeInTheDocument();
      expect(screen.getByText(/Link to Sample Batter A/)).toBeInTheDocument();
    });
  });
});
