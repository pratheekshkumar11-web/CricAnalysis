import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import OverviewPage from "@/app/page";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
}));

describe("OverviewPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders live backend and database counts when API responds", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/system/health")) {
        return new Response(
          JSON.stringify({
            status: "healthy",
            service: "CricAnalysis API",
            version: "0.1.0-phase1",
            environment: "development",
            timestamp: new Date().toISOString(),
            database: { connected: true, engine: "postgresql+asyncpg", detail: null },
            lakehouse: { ready: true, parquet_files: 0, detail: null },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(
        JSON.stringify({
          database_connected: true,
          database_error: null,
          counts: {
            players: 0,
            matches: 0,
            competitions: 0,
            seasons: 0,
            teams: 0,
            deliveries: 0,
            ingestion_jobs: 0,
            organizations: 0,
          },
          modules: [
            {
              key: "overview",
              name: "Overview",
              route: "/",
              phase: 1,
              status: "active",
              description: "Live database health.",
            },
          ],
          timestamp: new Date().toISOString(),
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    });

    vi.stubGlobal("fetch", fetchMock);

    render(<OverviewPage />);

    await waitFor(() => {
      expect(screen.getByText("Platform Overview")).toBeInTheDocument();
      expect(screen.getByText("Connected")).toBeInTheDocument();
      expect(screen.getByText("No Cricket Datasets Imported Yet")).toBeInTheDocument();
    });
  });

  it("shows explicit error state when backend cannot be reached", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("Network connection refused");
      })
    );

    render(<OverviewPage />);

    await waitFor(() => {
      expect(screen.getByText("Cannot Reach FastAPI Backend")).toBeInTheDocument();
    });
  });
});
