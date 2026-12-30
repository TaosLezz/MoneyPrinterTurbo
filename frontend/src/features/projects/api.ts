"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import { studioFetch } from "@/lib/api/http";
import { isActiveJob, type Job, type MediaRef } from "@/types/job";
import { stateFilterParam, type ProjectSort, type ProjectStateFilter } from "./logic";

export const PROJECTS_PATH = "/api/v1/studio/projects";
const PAGE = 30;

export type ProjectFilters = {
  search: string;
  engine: string | null;
  state: ProjectStateFilter;
  sort: ProjectSort;
};

export type ProjectPage = { projects: Job[]; next_cursor: string | null; total: number };
import type { components } from "@/lib/api/schema";

/** The server's detail; scenes, script, sources, findings, voices and versions are null when the engine did not write them. */
export type ProjectDetail = Omit<components["schemas"]["ProjectDetail"], "project" | "files"> & { project: Job; files: MediaRef[] };

export function projectsPath(filters: ProjectFilters, cursor: string | null): string {
  const params = new URLSearchParams({ limit: String(PAGE), sort: filters.sort });
  if (filters.search.trim()) params.set("search", filters.search.trim());
  if (filters.engine) params.set("engine", filters.engine);
  const state = stateFilterParam(filters.state);
  if (state) params.set("state", state);
  if (cursor) params.set("cursor", cursor);
  return `${PROJECTS_PATH}?${params}`;
}

/** Paged project list. Server-side search, filter and sort. */
export function useProjects(filters: ProjectFilters) {
  return useInfiniteQuery({
    queryKey: ["projects", "list", filters],
    queryFn: ({ pageParam, signal }) => studioFetch<ProjectPage>(projectsPath(filters, pageParam), { signal }),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    staleTime: 0,
  });
}

export function projectDetailPath(id: string) {
  return `${PROJECTS_PATH}/${encodeURIComponent(id)}`;
}

export function useProject(id: string | null) {
  return useQuery({
    queryKey: ["projects", "detail", id],
    queryFn: ({ signal }) => studioFetch<ProjectDetail>(projectDetailPath(id as string), { signal }),
    enabled: Boolean(id),
    refetchInterval: ({ state: { data } }) => {
      const job = data?.project;
      const publishing = job?.publishing?.state;
      return job && (isActiveJob(job) || publishing === "processing" || publishing === "pending") ? 3000 : false;
    },
    staleTime: 0,
    retry: 1,
  });
}

export function useDeleteProject() {
  const queryClient = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (id: string) =>
      studioFetch<void>(`${projectDetailPath(id)}?confirm=${encodeURIComponent(id)}`, { method: "DELETE" }),
    onSuccess: (_, id) => {
      queryClient.removeQueries({ queryKey: ["projects", "detail", id] });
      void queryClient.invalidateQueries({ queryKey: ["projects", "list"] });
    },
  });
}

export function useRevealProject() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (id: string) => studioFetch<void>(`${projectDetailPath(id)}/reveal`, { method: "POST" }),
  });
}

/** Rename a project's title. The server keeps engine files untouched. */
export function useRenameProject() {
  const queryClient = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: ({ id, title }: { id: string; title: string }) =>
      unwrap(api.PATCH("/api/v1/studio/projects/{project_id}", { params: { path: { project_id: id } }, body: { title } })),
    onSuccess: (_, { id }) => {
      void queryClient.invalidateQueries({ queryKey: ["projects", "detail", id] });
      void queryClient.invalidateQueries({ queryKey: ["projects", "list"] });
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}
