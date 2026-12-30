"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type VideoRow = components["schemas"]["VideoRow"];
export type VideoPage = components["schemas"]["VideoPage"];
export type VideoDetail = components["schemas"]["VideoDetail"];
export type TakeOut = components["schemas"]["TakeOut"];
export type JobRef = components["schemas"]["JobRef"];
export type Offsets = components["schemas"]["Offsets"];
export type Approved = components["schemas"]["Approved"];
export type Metrics = components["schemas"]["Metrics"];
export type ReadyOut = components["schemas"]["ReadyOut"];
export type TrendSettingsOut = components["schemas"]["TrendSettingsOut"];

export const FINAL_JOB_STATES = ["done", "failed", "cancelled", "interrupted"];

export function useTrendSettings() {
  return useQuery<TrendSettingsOut>({
    queryKey: ["trends", "settings"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/trends/settings", { signal })),
  });
}

export function useSetWeekly() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (weekly: boolean) => unwrap(api.PUT("/api/v1/studio/trends/settings", { body: { weekly } })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["trends", "settings"] }),
  });
}

export function useTrendVideos(query: string) {
  return useQuery<VideoPage>({
    queryKey: ["trends", "videos", query],
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/trends/videos", { params: { query: { q: query } }, signal })),
  });
}

export function useTrendReadiness() {
  return useQuery<ReadyOut>({
    queryKey: ["trends", "readiness"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/trends/readiness", { signal })),
    staleTime: 30_000,
  });
}

export function useTrendDetail(key: string | null) {
  return useQuery<VideoDetail>({
    queryKey: ["trends", "video", key],
    enabled: Boolean(key),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/trends/videos/{key}", { params: { path: { key: key! } }, signal })),
  });
}

export function useTrendJob(jobId: string | null) {
  return useQuery<JobRef>({
    queryKey: ["trends", "job", jobId],
    enabled: Boolean(jobId),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/trends/jobs/{job_id}", { params: { path: { job_id: jobId! } }, signal })),
    refetchInterval: (q) => (q.state.data && FINAL_JOB_STATES.includes(q.state.data.state) ? false : 1200),
  });
}

/** Every start button sends one request per click; the server answers the running job on a double click. */
export function useStartScan() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: () => unwrap(api.POST("/api/v1/studio/trends/scan")),
    onSettled: () => void qc.invalidateQueries({ queryKey: ["trends"] }),
  });
}

export function useStartSeparate(key: string) {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (rights: boolean) =>
      unwrap(api.POST("/api/v1/studio/trends/videos/{key}/separate", { params: { path: { key } }, body: { rights } })),
    onSettled: () => void qc.invalidateQueries({ queryKey: ["trends"] }),
  });
}

export function useStartEvaluate(key: string) {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: { rights: boolean; start: number; duration: number; other: number; length: number; prompt: string; text: string }) =>
      unwrap(api.POST("/api/v1/studio/trends/videos/{key}/evaluate", { params: { path: { key } }, body })),
    onSettled: () => void qc.invalidateQueries({ queryKey: ["trends"] }),
  });
}

export function useStartEnroll(key: string) {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: { rights: boolean; genre: string }) =>
      unwrap(api.POST("/api/v1/studio/trends/videos/{key}/enroll", { params: { path: { key } }, body })),
    onSettled: () => void qc.invalidateQueries({ queryKey: ["trends"] }),
  });
}

export function useUseVoice(key: string) {
  return useMutation({
    meta: { silent: true },
    mutationFn: () => unwrap(api.POST("/api/v1/studio/trends/videos/{key}/use", { params: { path: { key } } })),
  });
}

export function useRevealTakes(key: string) {
  return useMutation({
    meta: { silent: true },
    mutationFn: () => unwrap(api.POST("/api/v1/studio/trends/videos/{key}/reveal", { params: { path: { key } } })),
  });
}
