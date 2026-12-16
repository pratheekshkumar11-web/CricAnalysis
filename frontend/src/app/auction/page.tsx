import { ModuleScaffoldPage } from "@/components/ModuleScaffoldPage";

export default function AuctionStrategyPage() {
  return (
    <ModuleScaffoldPage
      title="Auction Strategy"
      subtitle="Private franchise shortlists, squad gap constraints, valuation ranges, and bid ceilings."
      targetPhase={5}
      emptyTitle="Auction Decision Support Scheduled for Phase 5"
      emptyDescription="This private franchise workspace will enforce tenant isolation, separate Player Quality from Franchise Suitability and Market Value, and require explicit human approval for every bid plan."
      capabilities={[
        "Strict separation of Global, Official Auction, and Private Shortlist pools",
        "Purse, overseas slots, role gaps, and squad size constraint planner",
        "Explainable market valuation range, proposed max bid, and stop-bid rule",
        "Mandatory human review and approval gate (never automated bidding)",
      ]}
    />
  );
}
