"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { studioFetch } from "@/lib/api/http";
import { useJob } from "@/lib/api/jobs";
import type { components } from "@/lib/api/schema";

export type SitcomOptions = components["schemas"]["SitcomOptions"];
export type CastMember = components["schemas"]["CastMember"];
export type EpisodeItem = components["schemas"]["EpisodeItem"];
export type EpisodeDetail = components["schemas"]["EpisodeDetail"];
export type StoryResult = components["schemas"]["StoryResult"];
export type Job = components["schemas"]["Job"];

const BASE = "/api/v1/studio/sitcom";

export function useSitcomOptions() {
  return useQuery<SitcomOptions>({
    queryKey: ["sitcom", "options"],
    queryFn: ({ signal }) => studioFetch<SitcomOptions>(`${BASE}/options`, { signal }),
    staleTime: 15_000,
  });
}

export type CharacterItem = { id: string; name: string; role: string; voice_id: string | null; locked: boolean };

/** The characters of the store that can be chosen for a role. Read only: the lock is applied on start. */
export function useCharacterChoices() {
  return useQuery<{ items: CharacterItem[] }>({
    queryKey: ["characters", "list"],
    queryFn: ({ signal }) => studioFetch<{ items: CharacterItem[] }>("/api/v1/studio/characters", { signal }),
    staleTime: 30_000,
  });
}

export function useEpisodes() {
  return useQuery<EpisodeItem[]>({
    queryKey: ["sitcom", "episodes"],
    queryFn: ({ signal }) => studioFetch<EpisodeItem[]>(`${BASE}/episodes`, { signal }),
    placeholderData: keepPreviousData,
  });
}

export function useEpisode(id: string | null) {
  return useQuery<EpisodeDetail>({
    queryKey: ["sitcom", "episode", id],
    queryFn: ({ signal }) => studioFetch<EpisodeDetail>(`${BASE}/episodes/${encodeURIComponent(id ?? "")}`, { signal }),
    enabled: Boolean(id),
  });
}

/** Starts the local writer. Returns the job; the dialogue arrives through `useStoryRun`. */
export function useWriteStory() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: { topic: string; idempotency_key: string }) =>
      studioFetch<Job>(`${BASE}/story`, { method: "POST", json: input }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });
}

/** Polls the dialogue run until the lines are written or the run ends. */
export function useStoryRun(local: string | null) {
  return useQuery<StoryResult>({
    queryKey: ["sitcom", "story", local],
    queryFn: ({ signal }) => studioFetch<StoryResult>(`${BASE}/story/${encodeURIComponent(local ?? "")}`, { signal }),
    enabled: Boolean(local),
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 1500;
      return data.dialogue === null && (data.job.state === "queued" || data.job.state === "running") ? 1500 : false;
    },
  });
}

export type StartEpisodeInput = {
  topic: string;
  story: { role: number; text: string }[] | null;
  voices: (string | null)[] | null;
  idempotency_key: string;
};

export function useStartEpisode() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: StartEpisodeInput) => studioFetch<Job>(`${BASE}/start`, { method: "POST", json: input }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });
}

/** The run of one episode, followed through the shared job stream (stage and frames as the engine reports them). */
export function useEpisodeJob(jobId: string | null) {
  return useJob(jobId, { streamConnected: false });
}

export function localOf(jobId: string): string {
  return jobId.slice(jobId.indexOf(":") + 1);
}
