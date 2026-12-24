import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PlayerExplorerWorkspace } from "@/components/PlayerExplorerWorkspace";
import { PlayerIntelligenceWorkspace } from "@/components/PlayerIntelligenceWorkspace";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("playerId=p-1"),
}));

if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

describe("Phase 4 Player Explorer and Intelligence UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Player Explorer with real backend directory rows", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(
          JSON.stringify({
            items: [
              {
                player_id: "p-1",
                canonical_name: "Sample Finisher One",
                country: "India",
                primary_role: "Finisher",
                batting_style: "Right-hand bat",
                bowling_style: null,
                identity_status: "VERIFIED",
                batting_runs: 145,
                batting_balls: 90,
                batting_average: 48.33,
                batting_strike_rate: 161.11,
                bowling_wickets: 0,
                bowling_balls: 0,
                bowling_economy: 0,
              },
            ],
            total: 1,
            derived_states_count: 90,
            filters: { competitions: [], seasons: [] },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      )
    );

    render(<PlayerExplorerWorkspace />);

    await waitFor(() => {
      expect(screen.getByText("Player Explorer")).toBeInTheDocument();
      expect(screen.getByText("Sample Finisher One")).toBeInTheDocument();
      expect(screen.getByText("161.11")).toBeInTheDocument();
    });
  });

  it("renders Player Intelligence pressure tier table cleanly", async () => {
    const sampleBlock = {
      matches: 2,
      innings: 2,
      not_outs: 1,
      runs: 60,
      balls_faced: 35,
      batting_average: 60,
      strike_rate: 171.43,
      fours: 5,
      sixes: 3,
      boundary_percentage: 22.86,
      dot_ball_percentage: 25.71,
      dismissals: 1,
      dismissal_frequency: 0.5,
      dismissal_rate_per_100_balls: 2.86,
      expected_runs: 48.5,
      runs_above_expected: 11.5,
    };

    const sampleBowl = {
      matches: 2,
      overs: "4.0",
      legal_balls: 24,
      runs_conceded: 28,
      wickets: 2,
      bowling_average: 14,
      economy_rate: 7,
      bowling_strike_rate: 12,
      dot_ball_percentage: 41.67,
      boundaries_conceded: 3,
      maidens: 0,
      expected_runs_conceded: 32,
      runs_saved_vs_expected: 4,
      expected_wickets: 1.3,
      wickets_above_expected: 0.7,
    };

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/analytics/players/p-1")) {
          return new Response(
            JSON.stringify({
              player: {
                id: "p-1",
                canonical_name: "Sample Finisher One",
                country: "India",
                primary_role: "Finisher",
                batting_style: "Right-hand bat",
                bowling_style: "Right-arm medium",
                bowling_category: "PACE",
                identity_status: "VERIFIED",
              },
              pressure_states_computed: true,
              batting: {
                overall: sampleBlock,
                by_phase: { DEATH: sampleBlock },
                by_pressure_tier: { HIGH: sampleBlock, HIGH_OR_CRITICAL: sampleBlock },
                vs_bowling_type: { PACE: sampleBlock },
                by_season: { "2025": sampleBlock },
                by_competition: { "Sample T20 Cup": sampleBlock },
                by_format: { T20: sampleBlock },
              },
              bowling: {
                overall: sampleBowl,
                by_phase: { DEATH: sampleBowl },
                by_pressure_tier: { HIGH: sampleBowl },
                by_season: { "2025": sampleBowl },
                by_competition: { "Sample T20 Cup": sampleBowl },
                by_format: { T20: sampleBowl },
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        return new Response(
          JSON.stringify({
            items: [
              {
                player_id: "p-1",
                canonical_name: "Sample Finisher One",
                country: "India",
                primary_role: "Finisher",
                batting_style: null,
                bowling_style: null,
                identity_status: "VERIFIED",
                batting_runs: 60,
                batting_balls: 35,
                batting_average: 60,
                batting_strike_rate: 171.43,
                bowling_wickets: 2,
                bowling_balls: 24,
                bowling_economy: 7,
              },
            ],
            total: 1,
            derived_states_count: 35,
            filters: { competitions: [], seasons: [] },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      })
    );

    render(<PlayerIntelligenceWorkspace />);

    await waitFor(() => {
      expect(screen.getByText("Player Intelligence")).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "Sample Finisher One" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("tab", { name: "Analytical & Pressure" }));

    await waitFor(() => {
      expect(screen.getByText("Batting Under BPS Pressure Tiers")).toBeInTheDocument();
    });
  });
});
