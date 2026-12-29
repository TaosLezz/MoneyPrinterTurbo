"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type BatchSummary = components["schemas"]["app__studio__batches__BatchSummary"];
export type BatchDetail = components["schemas"]["app__studio__batches__BatchDetail"];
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
