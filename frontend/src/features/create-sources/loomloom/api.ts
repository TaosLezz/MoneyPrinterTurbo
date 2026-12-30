"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type LoomOptions = components["schemas"]["LoomVideoOptionsOut"];
export type LoomQuote = components["schemas"]["LoomVideoQuoteOut"];
export type LoomRun = components["schemas"]["LoomVideoRunOut"];
export type LoomRuns = components["schemas"]["LoomVideoRunsOut"];
export type LoomStart = components["schemas"]["LoomVideoStartOut"];
export type LoomQuoteBody = components["schemas"]["LoomVideoQuoteIn"];

export const loomKeys = {
  options: ["loomloom", "options"] as const,
  runs: ["loomloom", "runs"] as const,
  run: (id: string) => ["loomloom", "run", id] as const,
};

const ACTIVE = new Set(["queued", "running"]);

export function useLoomOptions() {
  return useQuery({
    queryKey: loomKeys.options,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/loomloom/options", { signal })) as Promise<LoomOptions>,
    staleTime: 60_000,
    retry: false,
  });
}

export function useLoomRuns() {
  return useQuery({
    queryKey: loomKeys.runs,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/loomloom/runs", { signal })) as Promise<LoomRuns>,
    refetchInterval: (query) =>
      (query.state.data?.items ?? []).some((r) => ACTIVE.has(r.state)) ? 2500 : false,
  });
}

export function useLoomQuote() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: LoomQuoteBody) =>
      unwrap(api.POST("/api/v1/studio/loomloom/quote", { body })) as Promise<LoomQuote>,
  });
}

export function useLoomStart() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: { quote_token: string; signature: string; confirm: boolean }) =>
      unwrap(api.POST("/api/v1/studio/loomloom/runs", { body })) as Promise<LoomStart>,
    onSettled: () => void qc.invalidateQueries({ queryKey: loomKeys.runs }),
  });
}

export function useLoomChoice(runId: string) {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (chosen: number[]) =>
      unwrap(api.PUT("/api/v1/studio/loomloom/runs/{run_id}/choice", {
        params: { path: { run_id: runId } }, body: { chosen },
      })) as Promise<LoomRun>,
    onSuccess: (run) => qc.setQueryData(loomKeys.run(runId), run),
  });
}

export function useLoomRunAction(runId: string, action: "cancel" | "resume") {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (): Promise<LoomRun | LoomStart> =>
      action === "cancel"
        ? (unwrap(api.POST("/api/v1/studio/loomloom/runs/{run_id}/cancel", { params: { path: { run_id: runId } } })) as Promise<LoomRun>)
        : (unwrap(api.POST("/api/v1/studio/loomloom/runs/{run_id}/resume", { params: { path: { run_id: runId } } })) as Promise<LoomStart>),
    onSettled: () => void qc.invalidateQueries({ queryKey: loomKeys.runs }),
  });
}
