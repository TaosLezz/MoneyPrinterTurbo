"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { studioFetch } from "@/lib/api/http";
import type { components } from "@/lib/api/schema";

export type AnimeOptions = components["schemas"]["AnimeOptions"];
export type AnimeRun = components["schemas"]["AnimeRun"];
export type PlanResult = components["schemas"]["PlanResult"];
export type Planner = components["schemas"]["Planner"];
export type Job = components["schemas"]["Job"];

const BASE = "/api/v1/studio/anime";

export function localOf(jobId: string): string {
  return jobId.slice(jobId.indexOf(":") + 1);
}

export function useAnimeOptions() {
  return useQuery<AnimeOptions>({
    queryKey: ["anime", "options"],
    queryFn: ({ signal }) => studioFetch<AnimeOptions>(`${BASE}/options`, { signal }),
    staleTime: 15_000,
  });
}

export function useAnimeHistory() {
  return useQuery<AnimeRun[]>({
    queryKey: ["anime", "history"],
    queryFn: ({ signal }) => studioFetch<AnimeRun[]>(`${BASE}/history`, { signal }),
    placeholderData: keepPreviousData,
  });
}

export type PlanInput = { brief: string; planner: "local" | "codex"; consent_chatgpt: boolean; idempotency_key: string };

export function useStartPlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: PlanInput) => studioFetch<Job>(`${BASE}/plan`, { method: "POST", json: input }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });
}

/** Follows a planning run until its three shots are written or the run ends. */
export function usePlanResult(local: string | null) {
  return useQuery<PlanResult>({
    queryKey: ["anime", "plan", local],
    queryFn: ({ signal }) => studioFetch<PlanResult>(`${BASE}/plan/${encodeURIComponent(local ?? "")}`, { signal }),
    enabled: Boolean(local),
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 1500;
      return data.shots === null && (data.job.state === "queued" || data.job.state === "running") ? 1500 : false;
    },
  });
}

export type RenderInput = { shots: string[]; seed: number; size: "standard" | "light"; idempotency_key: string };

export function useStartRender() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: RenderInput) => studioFetch<Job>(`${BASE}/render`, { method: "POST", json: input }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });
}

/** One film: state and stages come from the job stream; the stills and shots come once it is done. */
export function useAnimeRun(local: string | null, enabled = true) {
  return useQuery<AnimeRun>({
    queryKey: ["anime", "run", local],
    queryFn: ({ signal }) => studioFetch<AnimeRun>(`${BASE}/runs/${encodeURIComponent(local ?? "")}`, { signal }),
    enabled: Boolean(local) && enabled,
  });
}
