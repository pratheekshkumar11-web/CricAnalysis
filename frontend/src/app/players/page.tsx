import { ModuleScaffoldPage } from "@/components/ModuleScaffoldPage";

export default function PlayerExplorerPage() {
  return (
    <ModuleScaffoldPage
      title="Player Explorer"
      subtitle="Multi-format scouting directory across competitions, seasons, and auction pools."
      targetPhase={3}
      emptyTitle="Player Explorer Unlocks After Data Ingestion & Analytics"
      emptyDescription="Once Phase 2 imports validated player, match, and delivery datasets with canonical identity resolution, you will be able to filter players by format, competition tier, role, and availability here."
      capabilities={[
        "Filter by format (T20, T10, The Hundred, ODI, Test, List A, FC)",
        "Distinguish IPL evidence from domestic T20 and T20I records",
        "Separate Global Scouting Pool from Official Auction Pool",
        "Surface Evidence Confidence tier alongside raw sample counts",
      ]}
    />
  );
}
