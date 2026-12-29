import type { ComponentType } from "react";

import type { Job } from "@/types/job";
import { LocalEnginePanel } from "./local-panel";
import { CreativeFilmPanel } from "./creative/CreativeFilmPanel";

/**
 * Engine-specific panels for a project's page. The page shows the common parts
 * (player, versions, files, properties); an engine adds its own panel here.
 *
 * Owners: `creative` by the creative editing agent (projects/creative/), `local` quality
 * report by the local-report agent. Add one line per engine; never import a panel from
 * another engine's folder. An engine without a panel shows nothing extra.
 */
export type EnginePanelProps = {
  job: Job;
  /** Moves the project's player to a second. Absent when the page has no player. */
  seek?: (seconds: number) => void;
};

export type EnginePanel = {
  /** Title of the section: a key of the projects messages. */
  title: "panelQuality" | "panelFilm";
  /** Where it goes on wide screens. */
  place: "scenes" | "properties" | "wide";
  Component: ComponentType<EnginePanelProps>;
};

export const ENGINE_PANELS: Record<string, EnginePanel> = {
  vietnamese: { title: "panelQuality", place: "properties", Component: LocalEnginePanel },
  creative: { title: "panelFilm", place: "wide", Component: CreativeFilmPanel },
};

export function enginePanelFor(engine: string): EnginePanel | null {
  return ENGINE_PANELS[engine] ?? null;
}
