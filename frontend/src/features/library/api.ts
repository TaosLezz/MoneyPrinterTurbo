"use client";
import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import type { LibraryFilters, LibrarySort } from "./url-state";

export type LibraryItem = components["schemas"]["LibraryItem"];
export type ItemPage = components["schemas"]["ItemPage"];
export type ItemDetail = components["schemas"]["ItemDetail"];
export type Facets = components["schemas"]["Facets"];
export type FacetOption = components["schemas"]["FacetOption"];
export type LibrarySummary = components["schemas"]["Summary"];
export type SourcesOut = components["schemas"]["SourcesOut"];
export type SourceOut = components["schemas"]["app__studio__library__models__SourceOut"];
export type Run = components["schemas"]["Run"];
export type CompareOut = components["schemas"]["app__studio__library__models__CompareOut"];
export type BackupOut = components["schemas"]["BackupOut"];

export const PAGE_SIZE = 60;

/** Query string for the list and the facets: the same filters give the same counts. */
export function filterQuery(f: LibraryFilters) {
  return {
    q: f.q || undefined,
    kind: f.kind ?? undefined,
    tag: f.tags.length ? f.tags : undefined,
    tag_mode: f.tagMode,
    topic: f.topic ?? undefined,
    voice: f.voice ?? undefined,
    source: f.source ?? undefined,
    style: f.style ?? undefined,
    state: f.state ?? undefined,
    orientation: f.orientation ?? undefined,
    duration_min: f.durationMin ?? undefined,
    duration_max: f.durationMax ?? undefined,
    date_from: f.dateFrom ?? undefined,
    date_to: f.dateTo ?? undefined,
  };
}

export function useLibraryItems(filters: LibraryFilters, sort: LibrarySort) {
  const query = filterQuery(filters);
  return useInfiniteQuery({
    queryKey: ["library", "items", query, sort],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      unwrap<ItemPage>(
        api.GET("/api/v1/studio/library/items", {
          params: { query: { ...query, sort, limit: PAGE_SIZE, cursor: pageParam ?? undefined } },
          signal,
        }),
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
  });
}

export function useLibraryFacets(filters: LibraryFilters) {
  const query = filterQuery(filters);
  return useQuery<Facets>({
    queryKey: ["library", "facets", query],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/library/facets", { params: { query }, signal })),
    placeholderData: keepPreviousData,
  });
}

export function useLibrarySummary() {
  return useQuery<LibrarySummary>({
    queryKey: ["library", "summary"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/library/summary", { signal })),
    refetchInterval: 15_000,
  });
}

export function useLibraryItem(id: string | null) {
  return useQuery<ItemDetail>({
    queryKey: ["library", "item", id],
    enabled: id !== null,
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/library/items/{asset_id}", { params: { path: { asset_id: id ?? "" } }, signal })),
  });
}

export function useLibraryCompare(ids: string[]) {
  return useQuery<CompareOut>({
    queryKey: ["library", "compare", ids],
    enabled: ids.length >= 2,
    queryFn: ({ signal }) => unwrap(api.POST("/api/v1/studio/library/compare", { body: { ids }, signal })),
  });
}

export function useLibrarySources() {
  return useQuery<SourcesOut>({
    queryKey: ["library", "sources"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/library/sources", { signal })),
    refetchInterval: 5_000,
  });
}

function useLibraryInvalidate() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: ["library"] });
}

export function usePatchTags(id: string) {
  const invalidate = useLibraryInvalidate();
  return useMutation({
    mutationFn: (body: { add_tags: string[]; remove_tags: string[] }) =>
      unwrap(api.PATCH("/api/v1/studio/library/items/{asset_id}", { params: { path: { asset_id: id } }, body })),
    onSuccess: invalidate,
  });
}

export function useBulkTags() {
  const invalidate = useLibraryInvalidate();
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: { ids: string[]; add_tags: string[]; remove_tags: string[] }) =>
      unwrap(api.POST("/api/v1/studio/library/tags/bulk", { body })),
    onSuccess: invalidate,
  });
}

export function useRetryItem(id: string) {
  const invalidate = useLibraryInvalidate();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/studio/library/items/{asset_id}/retry", { params: { path: { asset_id: id } } })),
    onSuccess: invalidate,
  });
}

export function useAddSource() {
  const invalidate = useLibraryInvalidate();
  return useMutation({
    meta: { silent: true },
    mutationFn: (path: string) => unwrap(api.POST("/api/v1/studio/library/sources", { body: { path } })),
    onSuccess: invalidate,
  });
}

export function useRemoveSource() {
  const invalidate = useLibraryInvalidate();
  return useMutation({
    mutationFn: (source: string) =>
      unwrap(api.DELETE("/api/v1/studio/library/sources/{source}", { params: { path: { source } } })),
    onSuccess: invalidate,
  });
}

export function useWorkerAction() {
  const invalidate = useLibraryInvalidate();
  return useMutation({
    mutationFn: (action: "pause" | "resume" | "rescan") =>
      unwrap(api.POST("/api/v1/studio/library/worker", { body: { action } })),
    onSuccess: invalidate,
  });
}

export function useBackup() {
  return useMutation<BackupOut>({
    meta: { silent: true },
    mutationFn: () => unwrap(api.POST("/api/v1/studio/library/backup")),
  });
}

/**
 * Asks the server for a one-time link to the ZIP (nothing is read here), then lets the browser
 * navigate to it so the file streams to disk. The link works once and for 60 s.
 */
export async function downloadZip(ids: string[]): Promise<void> {
  const data = await unwrap(api.POST("/api/v1/studio/library/archive", { body: { ids } }));
  window.location.assign(data.url);
}

export function useLibraryReport(asset_id: string, enabled: boolean) {
  return useQuery({
    queryKey: ["library", "report", asset_id],
    enabled,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/library/items/{asset_id}/report", { params: { path: { asset_id } }, signal })),
  });
}

export function useRevealItem(asset_id: string) {
  return useMutation({
    meta: { silent: true },
    mutationFn: () => unwrap(api.POST("/api/v1/studio/library/items/{asset_id}/reveal", { params: { path: { asset_id } } })),
  });
}
