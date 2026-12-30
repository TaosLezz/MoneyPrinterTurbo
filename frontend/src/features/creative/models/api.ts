"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { uploadFile, type UploadProgress } from "@/lib/upload";

export type ModelItem = components["schemas"]["ModelItem"];
export type ModelGuide = components["schemas"]["Guide"];
export type AddModelIn = components["schemas"]["AddIn"];
export type UploadResult = components["schemas"]["UploadResult"];

export const modelKeys = {
  list: ["creative", "models"] as const,
  guide: ["creative", "models", "guide"] as const,
};

export function useModels() {
  return useQuery({
    queryKey: modelKeys.list,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/creative/models", { signal })),
  });
}

export function useModelGuide() {
  return useQuery({
    queryKey: modelKeys.guide,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/creative/models/guide", { signal })),
    staleTime: 5 * 60_000,
  });
}

/** Sends the .glb as an upload (purpose model_3d); the engine checks it when it is added. */
export function sendModelFile(file: File, options: { signal: AbortSignal; onProgress: (p: UploadProgress) => void }) {
  return uploadFile<UploadResult>("/api/v1/studio/uploads/model_3d", file, { field: "file", ...options });
}

export function useAddModel() {
  const queryClient = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: AddModelIn) => unwrap(api.POST("/api/v1/studio/creative/models", { body })),
    onSettled: () => void queryClient.invalidateQueries({ queryKey: modelKeys.list }),
  });
}

export function useDeleteModel() {
  const queryClient = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (id: string) =>
      unwrap(api.DELETE("/api/v1/studio/creative/models/{id}", { params: { path: { id } } })),
    onSettled: () => void queryClient.invalidateQueries({ queryKey: modelKeys.list }),
  });
}

/** The starter set is downloaded only when the person presses the button. */
export function useStarterModels() {
  const queryClient = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: () => unwrap(api.POST("/api/v1/studio/creative/models/starter")),
    onSettled: () => void queryClient.invalidateQueries({ queryKey: modelKeys.list }),
  });
}

export type TrialOptions = components["schemas"]["TrialOptions"];
export type TrialIn = components["schemas"]["TrialIn"];

export function useTrialOptions() {
  return useQuery({
    queryKey: ["creative", "models", "trial-options"] as const,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/creative/models/trial-options", { signal })),
    staleTime: 5 * 60_000,
  });
}

/** Writes a trial storyboard for one model. Nothing is rendered: the scenes tab builds it when asked. */
export function useMakeTrial() {
  return useMutation({
    meta: { silent: true },
    mutationFn: ({ id, body }: { id: string; body: TrialIn }) =>
      unwrap(api.POST("/api/v1/studio/creative/models/{id}/trial", { params: { path: { id } }, body })),
  });
}
