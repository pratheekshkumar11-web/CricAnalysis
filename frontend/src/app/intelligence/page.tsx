import { ModuleScaffoldPage } from "@/components/ModuleScaffoldPage";

export default function PlayerIntelligencePage() {
  return (
    <ModuleScaffoldPage
      title="Player Intelligence"
      subtitle="Phase splits, Batter/Bowler Pressure Scores, reliability shrinkage, and SHAP drivers."
      targetPhase={3}
      emptyTitle="No Player Profiles Analysed Yet"
      emptyDescription="Player Intelligence requires validated ball-by-ball records (Phase 2), pre-delivery state & BPS/WPS calculations (Phase 3), and calibrated ML/reliability outputs (Phase 4)."
      capabilities={[
        "Separate Situation Pressure (BPS/WPS) from Player Pressure Performance",
        "Format-aware phases including 100-ball Hundred progression and Test sessions",
        "Decoupled Quality, Consistency/Reliability, and Evidence Confidence scores",
        "Evidence-backed strengths/weaknesses with exact sample counts & SHAP attributions",
      ]}
    />
  );
}
