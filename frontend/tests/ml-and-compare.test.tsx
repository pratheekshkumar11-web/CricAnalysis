import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MLStudioWorkspace } from "@/components/MLStudioWorkspace";
import { PlayerComparisonWorkspace } from "@/components/PlayerComparisonWorkspace";

if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

describe("Phase 5 ML Studio and Player Comparison UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders ML Studio AWAITING_DATA audit and SHAP non-causal disclaimer", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/api/v1/ml/audit")) {
          return new Response(
            JSON.stringify({
              ready_for_training: false,
              status: "AWAITING_DATA",
              reasons: ["Matches (1) below required minimum (15)."],
              total_deliveries: 236,
              total_matches: 1,
              total_seasons: 1,
              unique_batters: 2,
              unique_bowlers: 1,
              formats_present: ["T20"],
              seasons_present: ["2025"],
              verified_identity_pct: 50.0,
              missing_value_rates: {},
              class_balance: {},
              leakage_checks: {},
              thresholds: { min_matches: 15, min_deliveries: 1000, min_seasons: 2 },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.includes("/api/v1/ml/runs")) {
          return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
        }
        if (url.includes("/api/v1/ml/models")) {
          return new Response(
            JSON.stringify([
              {
                id: "m-1",
                model_name: "batting_expected_runs_xgboost",
                task_domain: "BATTING",
                task_name: "expected_runs",
                algorithm: "XGBoost",
                model_version: "5.0.0-test",
                feature_version: "5.0.0",
                training_run_id: "r-1",
                training_data_reference: "REAL_DB:ALL:1m/236d",
                trained_at: null,
                artifact_sha256: null,
                metrics: { validation: { rmse: 1.42 } },
                baseline_metrics: { validation: { rmse: 1.65 } },
                unseen_player_metrics: {},
                feature_importance: {
                  method: "XGBOOST_EXACT_TREESHAP",
                  disclaimer: "Predictive association only; NOT causal evidence.",
                  features: [{ feature: "num__batter_prior_sr", importance: 0.1234 }],
                },
                is_selected: true,
                model_status: "VALIDATED",
                approval_status: "PENDING_REVIEW",
                rejection_reason: null,
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        return new Response(
          JSON.stringify({ status: "AWAITING_DATA", message: "No archetypes yet.", items: [] }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      })
    );

    render(<MLStudioWorkspace />);
    await waitFor(() => {
      expect(screen.getByText("ML Studio & Model Registry")).toBeInTheDocument();
      expect(screen.getByText("AWAITING_DATA")).toBeInTheDocument();
      expect(screen.getByText(/Matches \(1\) below required minimum \(15\)/)).toBeInTheDocument();
      expect(screen.getByText(/Predictive association only; NOT causal evidence/)).toBeInTheDocument();
    });
  });

  it("renders Player Comparison 3-pillar reliability metrics and disparity warning", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/api/v1/analytics/players")) {
          return new Response(
            JSON.stringify({
              items: [
                {
                  player_id: "p-1",
                  canonical_name: "Veteran Batter",
                  country: "India",
                  primary_role: "Batter",
                  batting_style: "RHB",
                  bowling_style: null,
                  identity_status: "VERIFIED",
                  batting_runs: 400,
                  batting_balls: 300,
                  batting_average: 40,
                  batting_strike_rate: 133.3,
                  bowling_wickets: 0,
                  bowling_balls: 0,
                  bowling_economy: 0,
                },
                {
                  player_id: "p-2",
                  canonical_name: "New Prospect",
                  country: "India",
                  primary_role: "Finisher",
                  batting_style: "LHB",
                  bowling_style: null,
                  identity_status: "PROVISIONAL",
                  batting_runs: 40,
                  batting_balls: 20,
                  batting_average: 40,
                  batting_strike_rate: 200,
                  bowling_wickets: 0,
                  bowling_balls: 0,
                  bowling_economy: 0,
                },
              ],
              total: 2,
              derived_states_count: 320,
              filters: { competitions: [], seasons: [] },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        return new Response(
          JSON.stringify({
            format_code: "ALL",
            sample_size_warnings: ["Significant batting sample-size disparity detected."],
            players: [
              {
                player_id: "p-1",
                canonical_name: "Veteran Batter",
                country: "India",
                primary_role: "Batter",
                identity_status: "VERIFIED",
                batting_overall: { runs: 400, balls_faced: 300, strike_rate: 133.3, batting_average: 40 },
                bowling_overall: { wickets: 0, economy_rate: 0 },
                batting_high_pressure: { strike_rate: 145.0 },
                bowling_high_pressure: null,
                batting_reliability: {
                  performance_quality_score: 62.4,
                  reliability_score: 74.1,
                  evidence_confidence_score: 81.5,
                  ci_lower: 55.0,
                  ci_upper: 69.8,
                  shrinkage_k: 95.0,
                },
                bowling_reliability: null,
                archetypes: [],
              },
              {
                player_id: "p-2",
                canonical_name: "New Prospect",
                country: "India",
                primary_role: "Finisher",
                identity_status: "PROVISIONAL",
                batting_overall: { runs: 40, balls_faced: 20, strike_rate: 200, batting_average: 40 },
                bowling_overall: { wickets: 0, economy_rate: 0 },
                batting_high_pressure: { strike_rate: 190.0 },
                bowling_high_pressure: null,
                batting_reliability: {
                  performance_quality_score: 52.1,
                  reliability_score: 28.0,
                  evidence_confidence_score: 14.2,
                  ci_lower: 31.0,
                  ci_upper: 73.2,
                  shrinkage_k: 95.0,
                },
                bowling_reliability: null,
                archetypes: [],
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      })
    );

    render(<PlayerComparisonWorkspace />);
    await waitFor(() => {
      expect(screen.getByText("Sample-Size Disparity Warning")).toBeInTheDocument();
      expect(screen.getByText("62.4")).toBeInTheDocument();
      expect(screen.getByText("81.5")).toBeInTheDocument();
      expect(screen.getByText("14.2")).toBeInTheDocument();
    });
  });
});
