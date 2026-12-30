"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { studioFetch } from "@/lib/api/http";
import type { components } from "@/lib/api/schema";

export type AnalysisOptions = components["schemas"]["AnalysisOptions"];
export type AnalysisRun = components["schemas"]["AnalysisRun"];
export type AnalysisStart = components["schemas"]["AnalysisStart"];
export type AnalysisReport = components["schemas"]["AnalysisReport"];
export type Job = components["schemas"]["Job"];
export type LocalVideo = components["schemas"]["LocalVideo"];

const BASE = "/api/v1/studio/analysis";

export function localOf(jobId: string): string {
  return jobId.slice(jobId.indexOf(":") + 1);
}

export function exportHref(local: string, fmt: "html" | "pdf" | "json"): string {
  return `${BASE}/runs/${encodeURIComponent(local)}/export/${fmt}`;
}

export function useAnalysisOptions() {
  return useQuery<AnalysisOptions>({
    queryKey: ["analysis", "options"],
    queryFn: ({ signal }) => studioFetch<AnalysisOptions>(`${BASE}/options`, { signal }),
    staleTime: 15_000,
  });
}

export function useAnalysisHistory() {
  return useQuery<AnalysisRun[]>({
    queryKey: ["analysis", "history"],
    queryFn: ({ signal }) => studioFetch<AnalysisRun[]>(`${BASE}/history`, { signal }),
    placeholderData: keepPreviousData,
  });
}

export function useStartAnalysis() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (input: AnalysisStart) => studioFetch<Job>(`${BASE}/runs`, { method: "POST", json: input }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });
}

/** One analysis: its state comes from the job stream; the report arrives once the run is done. */
export function useAnalysisRun(local: string | null, enabled: boolean) {
  return useQuery<AnalysisRun>({
    queryKey: ["analysis", "run", local],
    queryFn: ({ signal }) => studioFetch<AnalysisRun>(`${BASE}/runs/${encodeURIComponent(local ?? "")}`, { signal }),
    enabled: Boolean(local) && enabled,
  });
}
