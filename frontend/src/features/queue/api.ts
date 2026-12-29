"use client";

import { useQuery } from "@tanstack/react-query";

import { studioFetch } from "@/lib/api/http";
import { getJob } from "@/lib/api/jobs";
import { useConnection } from "@/stores/connection";
import type { Job } from "@/types/job";
import { isActiveJob } from "@/types/job";

/**
 * The queue's list. The key starts with "jobs", so the shared stream keeps it live
 * (`writeJobEvent` updates every `["jobs", …]` list). It must not be used for single jobs.
 */
export const QUEUE_KEY = ["jobs", "queue"] as const;
const PAGE = 200;
const MAX_PAGES = 25;

type JobPage = { jobs: Job[]; next_cursor: string | null; total: number };

/** Every job, across pages of the server list. The cache stores a plain Job[]. */
export async function fetchAllJobs(signal?: AbortSignal): Promise<Job[]> {
  const jobs: Job[] = [];
  let cursor: string | null = null;
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const params = new URLSearchParams({ limit: String(PAGE) });
    if (cursor) params.set("cursor", cursor);
    const result: JobPage = await studioFetch<JobPage>(`/api/v1/studio/jobs?${params}`, { signal });
    jobs.push(...result.jobs);
    if (!result.next_cursor) break;
    cursor = result.next_cursor;
  }
  return jobs;
}

/** The queue list. Polls every 3 s only while the shared stream is down. */
export function useQueueJobs() {
  const streamConnected = useConnection((state) => state.streamConnected);
  return useQuery({
    queryKey: QUEUE_KEY,
    queryFn: ({ signal }) => fetchAllJobs(signal),
    staleTime: 0,
    retry: 1,
    refetchInterval: streamConnected ? false : 3000,
  });
}

/**
 * One job. Taken from the list when it is there (the stream keeps it live); otherwise
 * fetched once, so that a link to a job that has just started still opens.
 */
export function useQueueJob(id: string | null, jobs: Job[] | undefined) {
  const fromList = id && jobs ? jobs.find((job) => job.id === id) : undefined;
  const streamConnected = useConnection((state) => state.streamConnected);
  const fallback = useQuery({
    queryKey: ["queue", "item", id],
    queryFn: ({ signal }) => getJob(id as string, signal),
    enabled: Boolean(id) && !fromList && jobs !== undefined,
    refetchInterval: (query) => (query.state.data && isActiveJob(query.state.data) && !streamConnected ? 3000 : false),
  });
  return { job: fromList ?? fallback.data, isMissing: Boolean(id) && jobs !== undefined && !fromList && fallback.isError };
}

export type JobLog = { text: string; truncated: boolean };

/** Last lines of the log. Refreshes every 2 s while the job is active and the panel is open. */
export function useJobLog(id: string | null, active: boolean, follow: boolean) {
  return useQuery({
    queryKey: ["queue", "log", id],
    queryFn: ({ signal }) =>
      studioFetch<JobLog>(`/api/v1/studio/jobs/${encodeURIComponent(id as string)}/log?lines=400`, { signal }),
    enabled: Boolean(id),
    refetchInterval: active && follow ? 2000 : false,
  });
}
