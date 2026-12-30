"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { studioFetch } from "@/lib/api/http";
import type { components } from "@/lib/api/schema";

export type AnimeOptions = components["schemas"]["AnimeOptions"];
export type AnimeRun = components["schemas"]["AnimeRun"];
export type PlanResult = components["schemas"]["app__studio__anime__service__PlanResult"];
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
    meta: { silent: true },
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

export type RenderInput = { shots: string[]; seed: number; size: "standard" | "light"; brief: string; idempotency_key: string };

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

// --- Blender 3D bridge film ---------------------------------------------------------------

export type Scene3DOptions = components["schemas"]["Scene3DOptions"];
export type Scene3DRun = components["schemas"]["Scene3DRun"];
export type Scene3DPlan = components["schemas"]["Scene3DPlan"];
export type PlanRow = components["schemas"]["PlanRow"];
export type DuelOptions = components["schemas"]["DuelOptions"];
export type DuelRun = components["schemas"]["DuelRun"];

const S3 = `${BASE}/scene3d`;

export function useScene3DOptions() {
  return useQuery<Scene3DOptions>({
    queryKey: ["anime", "scene3d", "options"],
    queryFn: ({ signal }) => studioFetch<Scene3DOptions>(`${S3}/options`, { signal }),
    staleTime: 15_000,
  });
}

export function useScene3DHistory() {
  return useQuery<Scene3DRun[]>({
    queryKey: ["anime", "scene3d", "history"],
    queryFn: ({ signal }) => studioFetch<Scene3DRun[]>(`${S3}/history`, { signal }),
    placeholderData: keepPreviousData,
  });
}

export type Scene3DPlanInput = { brief: string; source: "local" | "codex"; consent_chatgpt: boolean; idempotency_key: string };
export type Scene3DPlanResult = components["schemas"]["app__studio__anime__scene3d__PlanResult"];

/** Reads the scene at once ("local") or starts a ChatGPT run that writes it ("codex"). */
export function useScene3DPlan() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (input: Scene3DPlanInput) => studioFetch<Scene3DPlanResult>(`${S3}/plan`, { method: "POST", json: input }),
    onSuccess: (result) => {
      if (result.job) void qc.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}

export function useScene3DPlanResult(local: string | null) {
  return useQuery<Scene3DPlanResult>({
    queryKey: ["anime", "scene3d", "plan", local],
    queryFn: ({ signal }) => studioFetch<Scene3DPlanResult>(`${S3}/plan/${encodeURIComponent(local ?? "")}`, { signal }),
    enabled: Boolean(local),
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 1500;
      return data.plan == null && (data.job?.state === "queued" || data.job?.state === "running") ? 1500 : false;
    },
  });
}

export type Scene3DRenderInput = { plan: Record<string, string>; resolution: "full" | "preview"; idempotency_key: string };

export function useScene3DRender() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (input: Scene3DRenderInput) => studioFetch<Job>(`${S3}/render`, { method: "POST", json: input }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });
}

export function useScene3DRun(local: string | null, enabled = true) {
  return useQuery<Scene3DRun>({
    queryKey: ["anime", "scene3d", "run", local],
    queryFn: ({ signal }) => studioFetch<Scene3DRun>(`${S3}/runs/${encodeURIComponent(local ?? "")}`, { signal }),
    enabled: Boolean(local) && enabled,
  });
}

// --- Duel animation ---------------------------------------------------------------------

const DUEL = `${BASE}/duel`;

export function useDuelOptions() {
  return useQuery<DuelOptions>({
    queryKey: ["anime", "duel", "options"],
    queryFn: ({ signal }) => studioFetch<DuelOptions>(`${DUEL}/options`, { signal }),
    staleTime: 15_000,
  });
}

export function useDuelHistory() {
  return useQuery<DuelRun[]>({
    queryKey: ["anime", "duel", "history"],
    queryFn: ({ signal }) => studioFetch<DuelRun[]>(`${DUEL}/history`, { signal }),
    placeholderData: keepPreviousData,
  });
}

export function useDuelRender() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (input: { palette: "sunset" | "moon"; idempotency_key: string }) =>
      studioFetch<Job>(`${DUEL}/render`, { method: "POST", json: input }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });
}

export function useDuelRun(local: string | null, enabled = true) {
  return useQuery<DuelRun>({
    queryKey: ["anime", "duel", "run", local],
    queryFn: ({ signal }) => studioFetch<DuelRun>(`${DUEL}/runs/${encodeURIComponent(local ?? "")}`, { signal }),
    enabled: Boolean(local) && enabled,
  });
}
