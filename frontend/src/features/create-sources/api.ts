"use client";

import { useMutation, useQuery } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { uploadFile, type UploadProgress } from "@/lib/upload";
import type { CheckOut, CatalogueOut, Params } from "./state";
import { buildParams } from "./state";

export type UploadResult = components["schemas"]["UploadResult"];
export type RestoreOut = components["schemas"]["RestoreOut"];
export type GenerateRun = components["schemas"]["GenerateRun"];
export type PreviewOut = components["schemas"]["PreviewOut"];

export const sourcesKeys = {
  catalogue: ["create-sources", "catalogue"] as const,
  check: (body: string) => ["create-sources", "check", body] as const,
  restore: (taskId: string) => ["create-sources", "restore", taskId] as const,
};

export function useCatalogue() {
  return useQuery({
    queryKey: sourcesKeys.catalogue,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/classic/catalogue", { params: { query: { lang: "vi" } }, signal })) as Promise<CatalogueOut>,
    staleTime: 30_000,
  });
}

/** Admission check. Never calls a provider. The result carries the signature a consent is bound to. */
export function useCheck() {
  return useMutation({
    mutationFn: (form: Params) =>
      unwrap(api.POST("/api/v1/studio/classic/check", { body: buildParams(form) as TaskVideoRequest, params: { query: { lang: "vi" } } })) as Promise<CheckOut>,
  });
}

export function useRestore(taskId: string | null) {
  return useQuery({
    enabled: taskId !== null,
    queryKey: sourcesKeys.restore(taskId ?? ""),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/classic/tasks/{task_id}/restore", { params: { path: { task_id: taskId ?? "" } }, signal })) as Promise<RestoreOut>,
    retry: false,
  });
}

/** Uploads a voice-over, BGM or material file. The answer's id is what the form keeps (never a path). */
export function uploadAsset(
  purpose: "voiceover" | "bgm" | "material",
  file: File,
  signal: AbortSignal,
  onProgress: (p: UploadProgress) => void,
): Promise<UploadResult> {
  return uploadFile<UploadResult>(`/api/v1/studio/uploads/${purpose}`, file, { field: "file", signal, onProgress });
}

export type GenerateBody = components["schemas"]["app__controllers__studio__classic__GenerateIn"];
export type TaskVideoRequest = components["schemas"]["TaskVideoRequest"];

/** Starts the video. The server refuses without the exact signature and the ticked consents. */
export function useGenerateVideo() {
  return useMutation({
    mutationFn: (body: GenerateBody) =>
      unwrap(api.POST("/api/v1/studio/classic/generate", { body })) as Promise<components["schemas"]["app__controllers__studio__classic__GenerateOut"]>,
  });
}

export function useGenerateScript() {
  return useMutation({
    mutationFn: (body: components["schemas"]["app__studio__create__models__GenerateIn"]) =>
      unwrap(api.POST("/api/v1/studio/scripts/generate", { body })) as Promise<GenerateRun>,
  });
}

export function useScriptRun(jobId: string | null) {
  return useQuery({
    enabled: jobId !== null,
    queryKey: ["create-sources", "script-run", jobId ?? ""],
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/scripts/generate/{job_id}", { params: { path: { job_id: jobId ?? "" } }, signal })) as Promise<GenerateRun>,
    refetchInterval: (q) => (q.state.data && ["queued", "running"].includes(q.state.data.state) ? 1500 : false),
  });
}
