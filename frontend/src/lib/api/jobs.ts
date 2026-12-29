"use client";

import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import type { Job } from "@/types/job";
import { isActiveJob } from "@/types/job";
import { studioFetch } from "./http";
import { ApiError } from "./errors";

export const JOBS_PATH = "/api/v1/studio/jobs";
/** Server-sent events: `job` (Job), `removed` ({id}), `snapshot` ({jobs}). */
export const JOBS_EVENTS_URL = `${JOBS_PATH}/events`;
/** Root of everything about jobs. Lists live under `["jobs", "list", …]` as Job[], single jobs under `["jobs", "item", id]`. */
export const jobsKey = ["jobs"] as const;
export const jobKey = (id: string) => ["jobs", "item", id] as const;

export type JobsFilter = {
  state?: "active" | "finished" | "all";
  parentId?: string;
};

export function jobsQueryKey(filter: JobsFilter = {}) {
  // The state is a view on the same data (`select`), so it is not part of the key.
  return [...jobsKey, "list", filter.parentId ?? ""] as const;
}

export type JobEvent =
  | { type: "job"; data: Job }
  | { type: "removed"; data: { id: string } }
  | { type: "snapshot"; data: { jobs: Job[] } };

/** Pure: applies one stream event to a list of jobs and returns the next list. */
export function applyJobEvent(jobs: Job[] | undefined, event: JobEvent): Job[] {
  if (event.type === "snapshot") return sortJobs(event.data.jobs);
  const current = jobs ?? [];
  if (event.type === "removed") return current.filter((job) => job.id !== event.data.id);
  const index = current.findIndex((job) => job.id === event.data.id);
  if (index === -1) return sortJobs([...current, event.data]);
  const next = current.slice();
  next[index] = event.data;
  return sortJobs(next);
}

/** Running jobs first, then newest first. */
export function sortJobs(jobs: Job[]): Job[] {
  const rank = (job: Job) => (isActiveJob(job) ? 0 : 1);
  return jobs
    .slice()
    .sort((a, b) => rank(a) - rank(b) || (b.created_at ?? 0) - (a.created_at ?? 0));
}

/** Writes one stream event into the cache. Used by the single shared SSE connection. */
export function writeJobEvent(queryClient: QueryClient, event: JobEvent) {
  for (const [key, current] of queryClient.getQueriesData<Job[]>({ queryKey: [...jobsKey, "list"] })) {
    if (!Array.isArray(current)) continue;
    const parentId = key[2];
    queryClient.setQueryData<Job[]>(key, applyJobEvent(current, forList(event, typeof parentId === "string" ? parentId : "")));
  }
  if (event.type === "job") queryClient.setQueryData<Job>(jobKey(event.data.id), event.data);
  if (event.type === "removed") queryClient.removeQueries({ queryKey: jobKey(event.data.id) });
}

/** A list of the children of one job must not collect the jobs of others. */
function forList(event: JobEvent, parentId: string): JobEvent {
  if (!parentId) return event;
  if (event.type === "snapshot") {
    return { type: "snapshot", data: { jobs: event.data.jobs.filter((job) => job.parent_id === parentId) } };
  }
  if (event.type === "job" && event.data.parent_id !== parentId) return { type: "removed", data: { id: event.data.id } };
  return event;
}

/** The URL for a jobs list. "active" and "finished" are groups of states and are narrowed in `useJobs`. */
export function listJobsPath(filter: JobsFilter = {}): string {
  const params = new URLSearchParams({ limit: "200" });
  if (filter.parentId) params.set("parent", filter.parentId);
  return `${JOBS_PATH}?${params}`;
}

export async function listJobs(filter: JobsFilter = {}, signal?: AbortSignal): Promise<Job[]> {
  const page = await studioFetch<{ jobs: Job[] }>(listJobsPath(filter), { signal });
  return page.jobs;
}

export function getJob(id: string, signal?: AbortSignal) {
  return studioFetch<Job>(`${JOBS_PATH}/${encodeURIComponent(id)}`, { signal });
}

/**
 * Jobs list. The shared stream keeps `["jobs", ...]` fresh; while the stream is
 * down (`streamConnected` false) it polls every 3 s.
 */
export function useJobs(filter: JobsFilter = {}, options: { streamConnected?: boolean } = {}) {
  return useQuery({
    queryKey: jobsQueryKey(filter),
    queryFn: ({ signal }) => listJobs(filter, signal),
    select: (jobs) => {
      if (filter.state === "active") return jobs.filter(isActiveJob);
      if (filter.state === "finished") return jobs.filter((job) => !isActiveJob(job));
      return jobs;
    },
    staleTime: 0,
    refetchInterval: options.streamConnected ? false : 3000,
  });
}

/** One job. Polls only while it is active and the stream is down. */
export function useJob(id: string | null | undefined, options: { streamConnected?: boolean } = {}) {
  return useQuery({
    queryKey: id ? jobKey(id) : (["jobs", "item", "none"] as const),
    queryFn: ({ signal }) => getJob(id as string, signal),
    enabled: Boolean(id),
    refetchInterval: (query) => {
      const job = query.state.data;
      if (options.streamConnected || !job) return false;
      return isActiveJob(job) ? 3000 : false;
    },
  });
}

type JobAction = "cancel" | "retry";

function jobAction(id: string, action: JobAction) {
  return studioFetch<Job>(`${JOBS_PATH}/${encodeURIComponent(id)}/${action}`, { method: "POST" });
}

export function useCancelJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => jobAction(id, "cancel"),
    onSuccess: (job) => writeJobEvent(queryClient, { type: "job", data: job }),
  });
}

export function useRetryJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => jobAction(id, "retry"),
    onSuccess: (job) => writeJobEvent(queryClient, { type: "job", data: job }),
  });
}

export function useDeleteJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      studioFetch<void>(`${JOBS_PATH}/${encodeURIComponent(id)}`, { method: "DELETE" }),
    onSuccess: (_, id) => writeJobEvent(queryClient, { type: "removed", data: { id } }),
  });
}

/** True when the job no longer exists on the server. */
export function isJobGone(error: unknown) {
  return error instanceof ApiError && error.status === 404;
}
