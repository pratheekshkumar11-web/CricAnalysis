import { ModuleScaffoldPage } from "@/components/ModuleScaffoldPage";

export default function PlayerComparisonPage() {
  return (
    <ModuleScaffoldPage
      title="Player Comparison"
      subtitle="Side-by-side numerical and analytical comparison for 2 to 3 candidates."
      targetPhase={4}
      emptyTitle="Comparison Engine Awaits Player Profiles"
      emptyDescription="Exact tabular and chart comparisons across batting/bowling phases, high-pressure impact, reliability, and expected contribution will activate once analytics and ML models are validated."
      capabilities={[
        "Exact numerical comparison tables (never decorative radar-only summaries)",
        "Phase-wise and pressure-bucket (Low/Moderate/High/Critical) comparisons",
        "Confidence intervals and sample-size disparity warnings",
        "KNN-discovered alternative candidates and franchise suitability delta",
      ]}
    />
  );
}
