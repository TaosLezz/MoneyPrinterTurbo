"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { isBuildActive } from "../logic";

export type BoardItem = components["schemas"]["BoardItem"];
export type BoardDetail = components["schemas"]["BoardDetail"];
export type EditIn = components["schemas"]["EditIn"];
export type EditResult = components["schemas"]["EditResult"];
export type BuildStatus = components["schemas"]["BuildStatus"];
export type FilmDetail = components["schemas"]["FilmDetail"];
export type BuildIn = components["schemas"]["FilmBuildIn"];

export const scenesKeys = {
  boards: ["creative", "boards"] as const,
  board: (token: string) => ["creative", "board", token] as const,
  build: (film: string) => ["creative", "build", film] as const,
  film: (film: string) => ["creative", "film", film] as const,
};

export function useBoards() {
  return useQuery({
    queryKey: scenesKeys.boards,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/creative/storyboards", { signal })),
    placeholderData: keepPreviousData,
    staleTime: 15_000,
  });
}

export function useBoard(token: string | null) {
  return useQuery({
    enabled: token !== null,
    queryKey: scenesKeys.board(token ?? ""),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/creative/storyboards/{token}", { params: { path: { token: token ?? "" } }, signal })),
    // The revision is what a save is checked against: never serve an old one.
    staleTime: 0,
  });
}

/** Saves a new version of a written storyboard. The original stays. */
export function useSaveBoard(token: string) {
  const queryClient = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: EditIn) =>
      unwrap(api.PUT("/api/v1/studio/creative/storyboards/{token}", { params: { path: { token } }, body })) as Promise<EditResult>,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: scenesKeys.boards }),
  });
}

export function useStartBuild() {
  const queryClient = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: BuildIn) => unwrap(api.POST("/api/v1/studio/creative/films", { body })) as Promise<BuildStatus>,
    onSuccess: (status) => {
      queryClient.setQueryData(scenesKeys.build(status.film), status);
      void queryClient.invalidateQueries({ queryKey: scenesKeys.boards });
    },
  });
}

/** Real progress from the engine while a build runs; stops polling by itself. */
export function useBuildStatus(film: string | null) {
  return useQuery({
    enabled: film !== null,
    queryKey: scenesKeys.build(film ?? ""),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/creative/films/{name}/build", { params: { path: { name: film ?? "" } }, signal })),
    refetchInterval: (query) => (query.state.data && isBuildActive(query.state.data.state) ? 1500 : false),
  });
}

export function useStopBuild() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (film: string) =>
      unwrap(api.POST("/api/v1/studio/creative/films/{name}/build/stop", { params: { path: { name: film } } })),
    onSettled: (_data, _error, film) => void queryClient.invalidateQueries({ queryKey: scenesKeys.build(film) }),
  });
}

export function useFilm(name: string | null) {
  return useQuery({
    enabled: name !== null,
    queryKey: scenesKeys.film(name ?? ""),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/creative/films/{name}", { params: { path: { name: name ?? "" } }, signal })),
  });
}
