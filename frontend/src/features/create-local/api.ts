"use client";

import { useMutation, useQuery } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import type { StartBody } from "./state";

export type RunStart = components["schemas"]["RunStart"];
export type RunReport = components["schemas"]["RunReport"];
export type SuggestionsOut = components["schemas"]["SuggestionsOut"];
export type VoiceOut = components["schemas"]["VoiceOut"];

export const localKeys = {
  options: ["create-local", "options"] as const,
  suggestions: ["create-local", "suggestions"] as const,
  voices: ["create-local", "voices"] as const,
  report: (runId: string) => ["create-local", "report", runId] as const,
};

export function useLocalOptions() {
  return useQuery({
    queryKey: localKeys.options,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/local/options", { signal })),
    staleTime: 30_000,
  });
}

export function useLocalSuggestions() {
  return useQuery({
    queryKey: localKeys.suggestions,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/local/suggestions", { signal })),
    staleTime: 5 * 60_000,
  });
}

/** Voices the engine can use. Only ready ones are offered; "Tự động" is always there (see state.ts). */
export function useLocalVoices() {
  return useQuery({
    queryKey: localKeys.voices,
    queryFn: async ({ signal }) => {
      const page = await unwrap(api.GET("/api/v1/studio/voices", { params: { query: { size: 200 } }, signal }));
      return page.items as VoiceOut[];
    },
    staleTime: 60_000,
  });
}

export function useStartLocal() {
  return useMutation({
    mutationFn: (body: StartBody) =>
      unwrap(api.POST("/api/v1/studio/local/start", { body })) as Promise<RunStart>,
  });
}

/** Polls the run while it works; stops on its own when it is done, failed or unknown. */
export function useLocalReport(runId: string | null) {
  return useQuery({
    enabled: runId !== null,
    queryKey: localKeys.report(runId ?? ""),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/local/runs/{run_id}/report", { params: { path: { run_id: runId ?? "" } }, signal })),
    refetchInterval: (query) => (["queued", "running"].includes(query.state.data?.state ?? "") ? 2000 : false),
  });
}
