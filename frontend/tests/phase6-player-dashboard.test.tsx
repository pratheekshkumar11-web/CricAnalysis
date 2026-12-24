import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PlayerExplorerWorkspace } from "@/components/PlayerExplorerWorkspace";
import { PlayerIntelligenceWorkspace } from "@/components/PlayerIntelligenceWorkspace";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("playerId=p-6"),
}));

if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

describe("Phase 6 Player Explorer and 3-Level Profile UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("supports Phase 6 filters, auction badges, coverage indicator, and column sorting", async () => {
    const fetchSpy = vi.fn(async (_input: RequestInfo | URL) =>
      new Response(
        JSON.stringify({
          items: [
            {
              player_id: "p-6",
              canonical_name: "Arjun Finisher",
              country: "India",
              primary_role: "Finisher",
              batting_style: "Right-hand bat",
              bowling_style: "Right-arm medium",
              identity_status: "VERIFIED",
              matches: 12,
              teams: ["Mumbai Test XI"],
              auction_status: "OFFICIAL_POOL",
              data_coverage_pct: 95.0,
              batting_runs: 340,
              batting_balls: 210,
              batting_average: 42.5,
              batting_strike_rate: 161.9,
              bowling_wickets: 4,
              bowling_balls: 36,
              bowling_economy: 7.5,
            },
          ],
          total: 1,
          derived_states_count: 246,
          filters: {
            competitions: [{ id: "c1", name: "IPL Test", format_code: "T20" }],
            seasons: [{ id: "s1", competition_id: "c1", label: "2025" }],
            teams: [{ id: "t1", name: "Mumbai Test XI" }],
            countries: ["India"],
            roles: ["Finisher"],
            batting_styles: ["Right-hand bat"],
            bowling_styles: ["Right-arm medium"],
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );
    vi.stubGlobal("fetch", fetchSpy);

    render(<PlayerExplorerWorkspace />);

    await waitFor(() => {
      expect(screen.getByText("Arjun Finisher")).toBeInTheDocument();
      expect(screen.getByText("OFFICIAL AUCTION")).toBeInTheDocument();
      expect(screen.getByText("95%")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Filter by auction availability"), {
      target: { value: "OFFICIAL_POOL" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Runs/i }));

    await waitFor(() => {
      const urls = fetchSpy.mock.calls.map((c) => String(c[0]));
      expect(urls.some((u) => u.includes("auction_status=OFFICIAL_POOL"))).toBe(true);
      expect(urls.some((u) => u.includes("sort_by=batting_runs"))).toBe(true);
    });
  });

  it("switches across Quick View, Analytical & Pressure, and Evidence tabs cleanly", async () => {
    const batBlock = {
      matches: 4,
      innings: 4,
      not_outs: 1,
      runs: 120,
      balls_faced: 75,
      batting_average: 40,
      strike_rate: 160,
      fours: 10,
      sixes: 6,
      boundary_percentage: 21.3,
      dot_ball_percentage: 24.0,
      dismissals: 3,
      dismissal_frequency: 0.75,
      dismissal_rate_per_100_balls: 4.0,
      expected_runs: 102.0,
      runs_above_expected: 18.0,
    };
    const bowlBlock = {
      matches: 2,
      overs: "4.0",
      legal_balls: 24,
      runs_conceded: 28,
      wickets: 2,
      bowling_average: 14.0,
      economy_rate: 7.0,
      bowling_strike_rate: 12.0,
      dot_ball_percentage: 41.7,
      boundaries_conceded: 3,
      boundary_conceded_percentage: 12.5,
      maidens: 0,
      expected_runs_conceded: 33.0,
      runs_saved_vs_expected: 5.0,
      expected_wickets: 1.5,
      wickets_above_expected: 0.5,
    };

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/api/v1/ml/reliability/")) {
          return new Response(
            JSON.stringify({
              player_id: "p-6",
              canonical_name: "Arjun Finisher",
              format_code: "ALL",
              batting: null,
              bowling: null,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.includes("/api/v1/analytics/players?")) {
          return new Response(
            JSON.stringify({
              items: [
                {
                  player_id: "p-6",
                  canonical_name: "Arjun Finisher",
                  country: "India",
                  primary_role: "Finisher",
                  batting_style: "RHB",
                  bowling_style: null,
                  identity_status: "VERIFIED",
                  batting_runs: 120,
                  batting_balls: 75,
                  batting_average: 40,
                  batting_strike_rate: 160,
                  bowling_wickets: 2,
                  bowling_balls: 24,
                  bowling_economy: 7.0,
                },
              ],
              total: 1,
              derived_states_count: 99,
              filters: { competitions: [], seasons: [] },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        return new Response(
          JSON.stringify({
            player: {
              id: "p-6",
              canonical_name: "Arjun Finisher",
              country: "India",
              primary_role: "Finisher",
              batting_style: "Right-hand bat",
              bowling_style: "Right-arm medium",
              bowling_category: "PACE",
              identity_status: "VERIFIED",
              auction_status: "OFFICIAL_POOL",
              teams: ["Mumbai Test XI"],
            },
            pressure_states_computed: true,
            batting: {
              overall: batBlock,
              by_phase: { DEATH: batBlock },
              by_pressure_tier: { HIGH: batBlock, HIGH_OR_CRITICAL: batBlock },
              vs_bowling_type: { PACE: batBlock },
              by_season: { "2025": batBlock },
              by_competition: { "IPL Test": batBlock },
              by_format: { T20: batBlock },
            },
            bowling: {
              overall: bowlBlock,
              by_phase: { DEATH: bowlBlock },
              by_pressure_tier: { HIGH: bowlBlock, HIGH_OR_CRITICAL: bowlBlock },
              by_season: { "2025": bowlBlock },
              by_competition: { "IPL Test": bowlBlock },
              by_format: { T20: bowlBlock },
            },
            pressure_dashboard: {
              batter: {
                pressure_strike_rate: 160.0,
                pressure_average: 40.0,
                pressure_dismissal_rate_per_100: 4.0,
                high_pressure_innings: 4,
                high_pressure_balls: 30,
                pressure_runs: 48,
                pressure_expected_runs: 40,
                pressure_runs_above_expected: 8,
                chase_performance: batBlock,
                collapse_response: batBlock,
                death_over_performance: batBlock,
              },
              bowler: {
                pressure_economy: 7.0,
                pressure_wickets: 2,
                pressure_legal_balls: 18,
                pressure_dot_pct: 41.7,
                pressure_boundary_conceded_pct: 12.5,
                pressure_runs_saved_vs_expected: 5.0,
                pressure_wickets_above_expected: 0.5,
                death_over_performance: bowlBlock,
                small_total_defence: bowlBlock,
              },
              distribution: {
                batter: { LOW: 20, MODERATE: 25, HIGH: 20, CRITICAL: 10 },
                bowler: { LOW: 6, MODERATE: 6, HIGH: 8, CRITICAL: 4 },
              },
            },
            match_by_match: [
              {
                match_id: "m-1",
                match_date: "2025-05-01",
                competition_name: "IPL Test",
                season_label: "2025",
                format_code: "T20",
                venue_name: "Wankhede",
                opponent_team: "Chennai Test XI",
                source_name: "Phase 6 Fixture",
                bat_runs: 45,
                bat_balls: 25,
                bat_dismissals: 1,
                bat_sr: 180.0,
                bat_expected_runs: 34.0,
                bat_delta_vs_expected: 11.0,
                bat_hp_balls: 10,
                bowl_overs: "2.0",
                bowl_legal_balls: 12,
                bowl_runs: 14,
                bowl_wickets: 1,
                bowl_econ: 7.0,
                bowl_expected_runs: 16.5,
                bowl_runs_saved: 2.5,
                bowl_hp_balls: 6,
                has_derived_states: true,
              },
            ],
            recent_form: {
              matches_window: 1,
              runs: 45,
              balls_faced: 25,
              strike_rate: 180.0,
              average: 45.0,
              wickets: 1,
              economy: 7.0,
              runs_vs_expected: 11.0,
            },
            evidence_view: {
              total_matches: 1,
              batting_balls: 75,
              bowling_legal_balls: 24,
              high_pressure_batting_balls: 30,
              high_pressure_bowling_balls: 18,
              data_coverage_pct: 100.0,
              data_sources: [
                {
                  name: "Phase 6 Fixture",
                  provider: "Test",
                  license_terms: "CC0",
                  deliveries: 99,
                },
              ],
              ml_predictions_status: "AWAITING_DATA",
              ml_models: [],
              reliability_summary: { batting: null, bowling: null },
            },
            strengths_and_weaknesses: [
              {
                category: "STRENGTH",
                discipline: "BATTING",
                title: "Strong death-over strike rate",
                detail: "Scoring at 160.0 SR across 4 innings.",
                metric_label: "SR 160.0",
                sample_balls: 75,
                sample_matches: 4,
                confidence: "HIGH",
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      })
    );

    render(<PlayerIntelligenceWorkspace />);

    await waitFor(() => {
      expect(screen.getByText("Strong death-over strike rate")).toBeInTheDocument();
      expect(screen.getByText("OFFICIAL AUCTION POOL")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("tab", { name: "Analytical & Pressure" }));
    await waitFor(() => {
      expect(screen.getByText(/Batter Pressure Dashboard/i)).toBeInTheDocument();
      expect(screen.getByText(/Bowler Pressure Dashboard/i)).toBeInTheDocument();
      expect(screen.getByText(/Match-by-Match Consistency Heatmap/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("tab", { name: "Evidence & Provenance" }));
    await waitFor(() => {
      expect(screen.getByText(/ML Status: AWAITING_DATA/i)).toBeInTheDocument();
      expect(screen.getAllByText("Phase 6 Fixture").length).toBeGreaterThanOrEqual(2);
      expect(screen.getByText("Chennai Test XI")).toBeInTheDocument();
    });
  });
});
