"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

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
    meta: { silent: true },
    mutationFn: ({ form, quoteId }: { form: Params; quoteId: string | null }) =>
      unwrap(
        api.POST("/api/v1/studio/classic/check", {
          body: buildParams(form) as never /* the generated body type requires every confirm flag; the server validates the form, see TaskVideoRequest */,
          params: { query: { lang: "vi", quote_id: quoteId } },
        }),
      ) as Promise<CheckOut>,
  });
}

export type QuoteOut = components["schemas"]["QuoteOut"];

/** "Xem giá": a free call for the live price of a paid source. The answer is valid for a few minutes (expires_at, unix seconds). */
export function useQuote() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (form: Params) =>
      unwrap(api.POST("/api/v1/studio/classic/quote", { body: buildParams(form) as never /* the generated body type requires every confirm flag; the server validates the form, see TaskVideoRequest */ })) as Promise<QuoteOut>,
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
  purpose: "voiceover" | "bgm" | "material" | "voice_reference",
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
    meta: { silent: true },
    mutationFn: (body: GenerateBody) =>
      unwrap(api.POST("/api/v1/studio/classic/generate", { body })) as Promise<components["schemas"]["app__controllers__studio__classic__GenerateOut"]>,
  });
}

export function useGenerateScript() {
  return useMutation({
    meta: { silent: true },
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

export type ScriptPromptOut = components["schemas"]["ScriptPromptOut"];

/** The default system prompt of the script step (the real text the server uses when the field is empty). */
export function useDefaultPrompt() {
  return useQuery({
    queryKey: ["create-sources", "default-prompt"],
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/classic/script-prompt/default", { signal })) as Promise<components["schemas"]["DefaultPromptOut"]>,
    staleTime: Infinity,
  });
}

/** The full prompt the script step sends to the language model. Reads only; nothing is saved. */
export function usePromptPreview() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: components["schemas"]["ScriptPromptIn"]) =>
      unwrap(api.POST("/api/v1/studio/classic/script-prompt/preview", { body })) as Promise<ScriptPromptOut>,
  });
}

export type KeywordsOut = components["schemas"]["KeywordsOut"];

/** "Lấy từ khóa": keywords for the script (English, or Chinese for Aigei). Notice only: no tick, nothing is charged by this call. */
export function useKeywords() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: components["schemas"]["KeywordsIn"]) =>
      unwrap(api.POST("/api/v1/studio/classic/keywords", { body })) as Promise<KeywordsOut>,
  });
}

/** Saves one setting that a catalogue field writes (e.g. app.useapi_music_model). Only the key the person changed is sent. */
export function useSettingSave() {
  const client = useQueryClient();
  return useMutation({
    meta: { silent: true },
    scope: { id: "classic-settings" },
    onSuccess: async (_, { path }) => {
      await client.invalidateQueries({ queryKey: ["settings", "values"] });
      if (path === "app.llm_provider") await client.invalidateQueries({ queryKey: ["scripts", "options"] });
    },
    mutationFn: ({ path, value }: { path: string; value: string | number | boolean | null }) =>
      unwrap(api.PATCH("/api/v1/studio/settings", { body: { revision: "", changes: { [path]: value } } })) as Promise<{ status: string }>,
  });
}

export type VoxcpmTranscriptOut = { text: string };

/** Recognises the text of a VoxCPM reference on this machine (nothing is sent to a provider). */
export function useVoxcpmTranscript() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (uploadId: string) =>
      unwrap(api.POST("/api/v1/studio/classic/voxcpm/transcript", { body: { upload_id: uploadId } })) as Promise<VoxcpmTranscriptOut>,
  });
}
