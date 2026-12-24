import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuctionStrategyWorkspace } from "@/components/AuctionStrategyWorkspace";

if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

describe("Phase 7 Auction Strategy Workspace", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders dashboard counts, separate quality/suitability/value scores, and human approval gate", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/api/v1/auction/organizations")) {
          return new Response(
            JSON.stringify([{ id: "org-1", name: "Franchise Alpha", slug: "alpha", organization_type: "FRANCHISE", is_active: true }]),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.includes("/api/v1/auction/rules")) {
          return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
        }
        if (url.includes("/api/v1/auction/dashboard")) {
          return new Response(
            JSON.stringify({
              competition_name: "IPL",
              season_label: "2025",
              auction_list_status: "REVIEW_PENDING",
              total_registered_candidates: 4,
              ambiguous_candidates: 1,
              unmatched_candidates: 1,
              profiles_analysed: 2,
              high_confidence_profiles: 1,
              shortlisted_candidates: 1,
              backup_candidates: 0,
              role_distribution: { Finisher: 2, "Pace Bowler": 2 },
              budget_remaining: 5000,
              currency: "INR_LAKHS",
              overseas_slots_remaining: 3,
              max_overseas: 8,
              players_needed_total: 5,
              auto_bid_enabled: false,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.includes("/api/v1/auction/shortlist")) {
          return new Response(
            JSON.stringify([
              {
                id: "sl-1",
                organization_id: "org-1",
                player_id: "p-1",
                canonical_name: "Test Finisher",
                target_role: "Finisher",
                priority_tier: "MUST_TARGET",
                is_backup_for_role: null,
                human_approval_status: "PENDING_REVIEW",
                human_max_bid_override: null,
                approved_by_name: null,
                approved_at: null,
                notes: null,
                in_official_pool: true,
                availability_status: "REGISTERED",
                is_overseas: false,
                player_quality_score: 68.5,
                player_quality_source: "EMPIRICAL_BAYES_ADJUSTED",
                suitability: {
                  suitability_score: 79.2,
                  components: {},
                  role_note: "Death batting SR 172.0",
                  t20_evidence_source: "Direct IPL competition evidence",
                  overseas_eligible: true,
                  overseas_slots_remaining: 3,
                  risk_factors: [],
                },
                valuation: {
                  valuation_type: "ESTIMATED_RANGE_SPECULATIVE",
                  currency: "INR_LAKHS",
                  base_price: 100,
                  low_estimate: 140,
                  midpoint_estimate: 200,
                  high_estimate: 260,
                  proposed_max_bid: 230,
                  reserve_safe_max_bid: 4880,
                  budget_impact_pct: 4.6,
                  uncertainty_level: "MODERATE",
                  has_historical_comps: false,
                  comparable_count: 0,
                  assumptions: [],
                  disclaimer: "NOT an official market price.",
                },
                bid_strategy: {
                  recommended_priority: "MUST_TARGET",
                  estimated_value_range: { low: 140, midpoint: 200, high: 260, currency: "INR_LAKHS" },
                  proposed_max_bid: 230,
                  uses_human_override: false,
                  human_approval_status: "PENDING_REVIEW",
                  budget_impact_pct: 4.6,
                  role_importance: "Critical gap (2 needed)",
                  backup_candidates: [],
                  stop_bid_condition: "Stop bidding above 230.00 INR_LAKHS.",
                  explanation: "Evidence-backed plan.",
                  auto_bid_enabled: false,
                },
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.includes("/api/v1/auction/requirements")) {
          return new Response("null", { status: 200, headers: { "Content-Type": "application/json" } });
        }
        return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
      })
    );

    render(<AuctionStrategyWorkspace />);

    await waitFor(() => {
      expect(screen.getByText("REVIEW_PENDING")).toBeInTheDocument();
      expect(screen.getByText(/automated bidding is permanently disabled/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("tab", { name: "Bid Strategy" }));
    await waitFor(() => {
      expect(screen.getByText("68.5 / 100")).toBeInTheDocument();
      expect(screen.getByText("79.2 / 100")).toBeInTheDocument();
      expect(screen.getByText(/140–260 INR_LAKHS/)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Approve Bid Plan/i })).toBeInTheDocument();
    });
  });
});
