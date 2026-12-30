"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { isActiveState } from "./logic";

export type Readiness = components["schemas"]["app__studio__creative__writers__Readiness"];
export type CallEstimate = components["schemas"]["CallEstimate"];
export type RequestSummary = components["schemas"]["RequestSummary"];
export type RequestDetail = components["schemas"]["RequestDetail"];
export type RequestIn = components["schemas"]["RequestIn"];

export const creativeKeys = {
  writers: ["creative", "writers"] as const,
  estimate: (count: number) => ["creative", "estimate", count] as const,
  requests: ["creative", "requests"] as const,
  request: (id: string) => ["creative", "request", id] as const,
};

export type CharacterChoice = { id: string; name: string; voice_id?: string | null };

/** Characters of the store that can narrate a film. Read only. */
export function useCharacterChoices() {
  return useQuery({
    queryKey: ["characters", "list"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/characters", { signal })),
    staleTime: 30_000,
    select: (data): CharacterChoice[] => data.items,
  });
}

export function useWriters() {
  return useQuery({
    queryKey: creativeKeys.writers,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/creative/writers", { signal })),
    staleTime: 30_000,
  });
}

export function useCallEstimate(count: number, enabled: boolean) {
  return useQuery({
    enabled,
    queryKey: creativeKeys.estimate(count),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/creative/writers/estimate", { params: { query: { count } }, signal })),
    staleTime: 30_000,
  });
}

export function useRequests() {
  return useQuery({
    queryKey: creativeKeys.requests,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/creative/requests", { signal })),
    placeholderData: keepPreviousData,
    // Only polls while something runs; the list itself is cheap.
    refetchInterval: (query) => (query.state.data?.some((r) => isActiveState(r.state)) ? 3000 : false),
  });
}

export function useRequest(id: string | null) {
  return useQuery({
    enabled: id !== null,
    queryKey: creativeKeys.request(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/creative/requests/{name}", { params: { path: { name: id ?? "" } }, signal })),
    refetchInterval: (query) => (query.state.data && isActiveState(query.state.data.state) ? 3000 : false),
  });
}

export function useStartRequest() {
  const queryClient = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: RequestIn) => unwrap(api.POST("/api/v1/studio/creative/requests", { body })),
    onSettled: () => queryClient.invalidateQueries({ queryKey: creativeKeys.requests }),
  });
}

export function useContinueRequest() {
  const queryClient = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: ({ id, consent }: { id: string; consent: boolean }) =>
      unwrap(api.POST("/api/v1/studio/creative/requests/{name}/continue", {
        params: { path: { name: id } },
        body: { consent },
      })),
    onSettled: (_data, _error, vars) => {
      void queryClient.invalidateQueries({ queryKey: creativeKeys.request(vars.id) });
      void queryClient.invalidateQueries({ queryKey: creativeKeys.requests });
    },
  });
}

export type SeriesSummary = components["schemas"]["SeriesSummary"];
export type SeriesDetail = components["schemas"]["SeriesDetail"];
export type SeriesEpisode = components["schemas"]["Episode"];

export const seriesKeys = {
  list: ["creative", "series"] as const,
  one: (id: string) => ["creative", "series", id] as const,
};

/** Local series of five films, newest first. Read only. */
export function useSeriesList() {
  return useQuery({
    queryKey: seriesKeys.list,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/creative/series", { signal })),
    staleTime: 10_000,
  });
}

/** One series. Polls while it is being made; stops when it is not. */
export function useSeries(id: string | null) {
  return useQuery({
    queryKey: seriesKeys.one(id ?? ""),
    enabled: Boolean(id),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/creative/series/{name}", { params: { path: { name: id ?? "" } }, signal })),
    refetchInterval: (query) => (query.state.data && isActiveState(query.state.data.state) ? 3000 : false),
  });
}

export function useStartSeries() {
  const queryClient = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (topic: string) =>
      unwrap(api.POST("/api/v1/studio/creative/series", { body: { topic } })),
    onSettled: () => queryClient.invalidateQueries({ queryKey: seriesKeys.list }),
  });
}
