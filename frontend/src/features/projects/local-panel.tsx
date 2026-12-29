"use client";

import { LocalReport } from "@/features/create-local/local-report";
import type { EnginePanelProps } from "./engine-panels";

const PREFIX = "vietnamese:";

/** Quality report of a Studio Việt run. The job id is "vietnamese:<run id>". */
export function LocalEnginePanel({ job }: EnginePanelProps) {
  const runId = job.id.startsWith(PREFIX) ? job.id.slice(PREFIX.length) : job.id;
  return <LocalReport runId={runId} />;
}
