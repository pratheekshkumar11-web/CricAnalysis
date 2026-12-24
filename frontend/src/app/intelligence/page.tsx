import React, { Suspense } from "react";
import { LoadingState } from "@/components/StatusStates";
import { PlayerIntelligenceWorkspace } from "@/components/PlayerIntelligenceWorkspace";

export default function PlayerIntelligencePage() {
  return (
    <Suspense fallback={<LoadingState label="Loading player intelligence..." />}>
      <PlayerIntelligenceWorkspace />
    </Suspense>
  );
}
