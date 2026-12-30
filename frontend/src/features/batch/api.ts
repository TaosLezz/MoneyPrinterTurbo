"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type BatchSummary = components["schemas"]["BatchSummary"];
export type BatchDetail = components["schemas"]["BatchDetail"];
export type BatchItem = BatchDetail["items"][number];
export type BatchIn = components["schemas"]["BatchIn"];
export type BuildIn = components["schemas"]["BuildIn"];

const KEY = ["batch"] as const;

export function useBatches() {
  return useQuery<BatchSummary[]>({
    queryKey: [...KEY, "list"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/batches", { signal })),
  });
}

export function useBatch(id: string | null) {
  return useQuery<BatchDetail>({
    queryKey: [...KEY, "detail", id],
    enabled: Boolean(id),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/batches/{batch_id}", { params: { path: { batch_id: id ?? "" } }, signal })),
    // A running batch refreshes itself; a finished or waiting one does not poll.
    refetchInterval: (query) => {
      const state = query.state.data?.state;
      return state === "writing" || state === "running" ? 3000 : false;
    },
  });
}

/** Every change returns the whole batch: write it into the cache so the screen never shows old rows. */
function useChange<V>(call: (id: string, body: V) => Promise<BatchDetail>) {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: ({ id, body }: { id: string; body: V }) => call(id, body),
    onSuccess: (detail) => {
      qc.setQueryData([...KEY, "detail", detail.id], detail);
      void qc.invalidateQueries({ queryKey: [...KEY, "list"] });
    },
  });
}

export function useCreateBatch() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: BatchIn) => unwrap(api.POST("/api/v1/studio/batches", { body })),
    onSuccess: (detail) => {
      qc.setQueryData([...KEY, "detail", detail.id], detail);
      void qc.invalidateQueries({ queryKey: [...KEY, "list"] });
    },
  });
}

export const useBuildBatch = () =>
  useChange((id, body: BuildIn) =>
    unwrap(api.POST("/api/v1/studio/batches/{batch_id}/build", { params: { path: { batch_id: id } }, body })));

export const useCancelBatch = () =>
  useChange((id) => unwrap(api.POST("/api/v1/studio/batches/{batch_id}/cancel", { params: { path: { batch_id: id } } })));

export const useAddItem = () =>
  useChange((id, body: { idea: string; consent: boolean }) =>
    unwrap(api.POST("/api/v1/studio/batches/{batch_id}/items", { params: { path: { batch_id: id } }, body })));

export const useEditItem = () =>
  useChange((id, body: { n: number; idea: string }) =>
    unwrap(api.PATCH("/api/v1/studio/batches/{batch_id}/items/{n}", {
      params: { path: { batch_id: id, n: body.n } }, body: { idea: body.idea },
    })));

export const useRemoveItem = () =>
  useChange((id, body: { n: number }) =>
    unwrap(api.DELETE("/api/v1/studio/batches/{batch_id}/items/{n}", { params: { path: { batch_id: id, n: body.n } } })));

export const useCancelItem = () =>
  useChange((id, body: { n: number }) =>
    unwrap(api.POST("/api/v1/studio/batches/{batch_id}/items/{n}/cancel", { params: { path: { batch_id: id, n: body.n } } })));

export const useRetryItem = () =>
  useChange((id, body: { n: number }) =>
    unwrap(api.POST("/api/v1/studio/batches/{batch_id}/items/{n}/retry", { params: { path: { batch_id: id, n: body.n } } })));

export type AnglesIn = components["schemas"]["AnglesIn"];
export type AnglesOut = components["schemas"]["AnglesOut"];
export type StyleOption = components["schemas"]["StyleOut"];

/** Ready state of every kind of video on this machine (the same list the home page uses). */
export function useStyleOptions() {
  return useQuery<StyleOption[]>({
    queryKey: ["create", "options"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/create/options", { signal })),
    staleTime: 30_000,
  });
}

/** Different angles from the configured writer. Rejects with 409 when no writer is ready (the person types them). */
export function useWriteAngles() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: AnglesIn) => unwrap(api.POST("/api/v1/studio/batches/angles", { body })),
  });
}

/** The voice the home plan would pick for a Studio Việt video (people name, or the problem to fix). */
export function usePlanVoice(topic: string, enabled: boolean) {
  return useQuery({
    queryKey: ["create", "plan-voice", topic],
    enabled: enabled && topic.trim().length > 0,
    queryFn: ({ signal }) =>
      unwrap(api.POST("/api/v1/studio/create/plan", {
        body: { topic: topic.trim(), style: "local", seconds: 30, ratio: "9:16", count: 1, script: "", voice: "" },
        signal,
      })),
    staleTime: 30_000,
  });
}
