"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import type { Doc, Line } from "./editor-model";

export type ScriptRecord = components["schemas"]["ScriptRecord"];
export type ScriptSummary = components["schemas"]["ScriptSummary"];
export type ScriptOptions = components["schemas"]["ScriptOptions"];
export type GenerateRun = components["schemas"]["GenerateRun"];
export type TrashItem = components["schemas"]["TrashItem"];
export type LoomRunOut = components["schemas"]["LoomRunOut"];
export type LoomQuoteOut = components["schemas"]["LoomQuoteOut"];

export const scriptKeys = {
  all: ["scripts"] as const,
  list: (q: string) => ["scripts", "list", q] as const,
  trash: ["scripts", "trash"] as const,
  one: (id: string) => ["scripts", "one", id] as const,
  options: ["scripts", "options"] as const,
};

export function docToBody(doc: Doc, baseRevision?: number | null) {
  return {
    title: doc.title,
    topic: doc.topic,
    target_engine: doc.target_engine,
    lines: doc.lines.map((line) => ({
      id: line.id,
      speaker: line.speaker,
      text: line.text,
      voice: line.voice,
      note: line.note,
      seconds: line.seconds,
    })),
    ...(baseRevision !== undefined ? { base_revision: baseRevision } : {}),
  };
}

export function recordToDoc(record: ScriptRecord): Doc {
  return {
    title: record.title,
    topic: record.topic,
    target_engine: record.target_engine,
    lines: record.lines.map((line) => ({
      id: line.id,
      speaker: line.speaker ?? null,
      text: line.text,
      voice: line.voice ?? null,
      note: line.note ?? null,
      seconds: line.seconds ?? null,
    })) as Line[],
  };
}

export function useScriptOptions() {
  return useQuery({
    queryKey: scriptKeys.options,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/scripts/options", { signal })),
    staleTime: 30_000,
  });
}

export function useScriptList(q: string) {
  return useQuery({
    queryKey: scriptKeys.list(q),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/scripts", { params: { query: { q, limit: 200 } }, signal })),
  });
}

export function useTrash() {
  return useQuery({
    queryKey: scriptKeys.trash,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/scripts/trash", { signal })),
  });
}

export function useScript(id: string | null) {
  return useQuery({
    enabled: id !== null,
    queryKey: scriptKeys.one(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/scripts/{script_id}", { params: { path: { script_id: id ?? "" } }, signal })),
  });
}

export function useSaveScript() {
  const client = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: async (input: { id: string | null; doc: Doc; baseRevision: number | null }) => {
      if (input.id === null) {
        return unwrap(api.POST("/api/v1/studio/scripts", { body: docToBody(input.doc) })) as Promise<ScriptRecord>;
      }
      return unwrap(
        api.PUT("/api/v1/studio/scripts/{script_id}", {
          params: { path: { script_id: input.id } },
          body: docToBody(input.doc, input.baseRevision ?? 1),
        }),
      ) as Promise<ScriptRecord>;
    },
    onSuccess: (record) => {
      client.setQueryData(scriptKeys.one(record.id), record);
      void client.invalidateQueries({ queryKey: ["scripts", "list"] });
    },
  });
}

export function useDeleteScript() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE("/api/v1/studio/scripts/{script_id}", { params: { path: { script_id: id } } })),
    onSuccess: () => void client.invalidateQueries({ queryKey: scriptKeys.all }),
  });
}

export function useDuplicateScript() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(api.POST("/api/v1/studio/scripts/{script_id}/duplicate", { params: { path: { script_id: id } } })),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["scripts", "list"] }),
  });
}

export function useRestoreScript() {
  const client = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (trashId: string) =>
      unwrap(api.POST("/api/v1/studio/scripts/trash/{trash_id}/restore", { params: { path: { trash_id: trashId } } })),
    onSuccess: () => void client.invalidateQueries({ queryKey: scriptKeys.all }),
  });
}

export function useImportText() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (text: string) =>
      unwrap(api.POST("/api/v1/studio/scripts/import-text", { body: { text, title: "", topic: "", target_engine: "local" } })),
  });
}

export function useGenerate() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: components["schemas"]["app__studio__create__models__GenerateIn"]) =>
      unwrap(api.POST("/api/v1/studio/scripts/generate", { body })) as Promise<GenerateRun>,
  });
}

/** Polls a script write until it ends. Stops on its own; cancel is a separate call. */
export function useGenerateStatus(jobId: string | null) {
  return useQuery({
    enabled: jobId !== null,
    queryKey: ["scripts", "generate", jobId ?? ""],
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/studio/scripts/generate/{job_id}", { params: { path: { job_id: jobId ?? "" } }, signal }),
      ) as Promise<GenerateRun>,
    refetchInterval: (query) => (query.state.data && ["queued", "running"].includes(query.state.data.state) ? 1000 : false),
    gcTime: 60_000,
  });
}

export function useCancelGenerate() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (jobId: string) =>
      unwrap(api.DELETE("/api/v1/studio/scripts/generate/{job_id}", { params: { path: { job_id: jobId } } })) as Promise<GenerateRun>,
  });
}

export function useLoomQuote() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: components["schemas"]["LoomQuoteIn"]) =>
      unwrap(api.POST("/api/v1/studio/scripts/loomloom/quote", { body })) as Promise<LoomQuoteOut>,
  });
}

export function useLoomRun() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (quoteToken: string) =>
      unwrap(api.POST("/api/v1/studio/scripts/loomloom/runs", { body: { quote_token: quoteToken, confirm: true } })) as Promise<LoomRunOut>,
  });
}

export function useLoomStatus(runId: string | null) {
  return useQuery({
    enabled: runId !== null,
    queryKey: ["scripts", "loomloom", runId ?? ""],
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/scripts/loomloom/runs/{run_id}", { params: { path: { run_id: runId ?? "" } }, signal })) as Promise<LoomRunOut>,
    refetchInterval: (query) => (query.state.data?.status === "running" ? 2000 : false),
  });
}

export function useLoomResume() {
  return useMutation({
    mutationFn: (runId: string) =>
      unwrap(api.POST("/api/v1/studio/scripts/loomloom/runs/{run_id}/resume", { params: { path: { run_id: runId } } })) as Promise<LoomRunOut>,
  });
}

export function useLoomForget() {
  return useMutation({
    mutationFn: (runId: string) =>
      unwrap(api.DELETE("/api/v1/studio/scripts/loomloom/runs/{run_id}", { params: { path: { run_id: runId } } })),
  });
}
