"use client";

import { useLocalReport } from "@/features/create-local/api";
import { LocalReport } from "@/features/create-local/local-report";
import { ApiError } from "@/lib/api/errors";
import type { EnginePanelProps } from "./engine-panels";

const PREFIX = "vietnamese:";

/** Quality report of a Studio Việt run. The job id is "vietnamese:<run id>". */
export function LocalEnginePanel({ job }: EnginePanelProps) {
  const runId = job.id.startsWith(PREFIX) ? job.id.slice(PREFIX.length) : job.id;
  const { error } = useLocalReport(runId);
  // A run from before reports were kept has none: the video is fine, so there is nothing to warn about.
  if (error instanceof ApiError && error.status === 404) return null;
  return <LocalReport runId={runId} />;
}
