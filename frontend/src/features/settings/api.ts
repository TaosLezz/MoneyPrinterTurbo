import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

type S = components["schemas"];

import type { Draft } from "./model";
import { buildPatch } from "./model";

export const settingsKeys = {
  catalogue: ["settings", "catalogue"] as const,
  values: ["settings", "values"] as const,
};

export function useSettingsCatalogue(lang = "vi") {
  return useQuery({
    queryKey: [...settingsKeys.catalogue, lang],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/settings/catalogue", { params: { query: { lang } }, signal })),
    staleTime: Infinity,
  });
}

export function useSettingsValues() {
  return useQuery({
    queryKey: settingsKeys.values,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/settings", { signal })),
  });
}

/** Saves only what the draft holds. On success the values are read again from the server. */
export function useSaveSettings() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: async ({ draft, revision, confirmHosts = [] }: { draft: Draft; revision: string; confirmHosts?: string[] }) => {
      const { changes, clear, remove } = buildPatch(draft);
      return unwrap(api.PATCH("/api/v1/studio/settings", { body: { revision, changes, clear, remove, confirm_hosts: confirmHosts } }));
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: settingsKeys.values }),
  });
}

/* ---- connection test, model lists, logins, caches, studio status ---------------------------- */

export function useStartLlmTest() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (provider: string) =>
      unwrap(api.POST("/api/v1/studio/settings/connection/llm", { body: { provider, confirm_paid: true } })),
  });
}

/** Polls a test until it is no longer running; the server reports `timeout` when it stops waiting. */
export function useLlmTestJob(jobId: string | null) {
  return useQuery({
    queryKey: ["settings", "llm-test", jobId],
    enabled: Boolean(jobId),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/settings/connection/{job_id}", { params: { path: { job_id: jobId! } }, signal })),
    refetchInterval: (q) => (q.state.data?.state === "running" ? 800 : false),
  });
}

export function useCancelLlmTest() {
  return useMutation({
    mutationFn: (jobId: string) =>
      unwrap(api.POST("/api/v1/studio/settings/connection/{job_id}/cancel", { params: { path: { job_id: jobId } } })),
  });
}

export function useModelList(kind: "llm" | "tts" | "video" | "image", provider: string, enabled: boolean) {
  return useQuery({
    queryKey: ["settings", "models", kind, provider],
    enabled: enabled && Boolean(provider),
    staleTime: 60_000,
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/settings/models/{kind}", { params: { path: { kind }, query: { provider } }, signal })),
  });
}

export function useLogin(provider: string) {
  return useQuery({
    queryKey: ["settings", "login", provider],
    enabled: Boolean(provider),
    queryFn: ({ signal }) =>
      unwrap<S["LoginStateOut"]>(api.GET("/api/v1/studio/settings/logins/{provider}", { params: { path: { provider } }, signal })),
    refetchInterval: (q) => (q.state.data?.pending ? 2000 : false),
  });
}

export function useLoginAction(provider: string, region = "") {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: async (action: "start" | "poll" | "cancel" | "disconnect") => {
      const path = { provider } as const;
      if (action === "start") return unwrap(api.POST("/api/v1/studio/settings/logins/{provider}/start", { params: { path }, body: { region } }));
      if (action === "poll") return unwrap(api.POST("/api/v1/studio/settings/logins/{provider}/poll", { params: { path } }));
      if (action === "cancel") return unwrap(api.POST("/api/v1/studio/settings/logins/{provider}/cancel", { params: { path } }));
      return unwrap(api.POST("/api/v1/studio/settings/logins/{provider}/disconnect", { params: { path } }));
    },
    onSuccess: (data) => qc.setQueryData(["settings", "login", provider], data),
  });
}

export function useCaches() {
  return useQuery({
    queryKey: ["settings", "caches"],
    queryFn: ({ signal }) => unwrap<S["CachesOut"]>(api.GET("/api/v1/studio/settings/caches", { signal })),
  });
}

export function useClearCache() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ cache, maxAgeDays }: { cache: string; maxAgeDays: number | null }) =>
      unwrap<S["CacheClearOut"]>(api.POST("/api/v1/studio/settings/caches/{cache}/clear", {
        params: { path: { cache } },
        body: { max_age_days: maxAgeDays, confirm: true },
      })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["settings", "caches"] }),
  });
}

export function useStudioStatus() {
  return useQuery({
    queryKey: ["settings", "studio"],
    queryFn: ({ signal }) => unwrap<S["StudioStatusOut"]>(api.GET("/api/v1/studio/settings/studio", { signal })),
  });
}

/* ---- storage folder of the desktop app (outside the configuration file) ----------------------- */

export function useFolderAction() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (action: "pick" | "open") =>
      unwrap(api.POST("/api/v1/studio/settings/desktop-storage/{action}", { params: { path: { action } } })),
    retry: false,
  });
}

export function useDesktopStorage() {
  return useQuery<S["DesktopStorageOut"]>({
    queryKey: ["settings", "desktop-storage"],
    refetchInterval: (q) => q.state.data?.busy ? 5000 : false,
    queryFn: ({ signal }) => unwrap<S["DesktopStorageOut"]>(api.GET("/api/v1/studio/settings/desktop-storage", { signal })),
  });
}

export function useSaveDesktopStorage() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (path: string) =>
      unwrap<S["DesktopStorageOut"]>(api.PUT("/api/v1/studio/settings/desktop-storage", { body: { path } })),
    onSuccess: (data) => qc.setQueryData(["settings", "desktop-storage"], data),
  });
}

/* ---- free connection checks of the music services (no credits, no music made) ----------------- */

export function useRunMusicCheck() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (check: string) =>
      unwrap<S["app__controllers__studio__settings__CheckOut"]>(api.POST("/api/v1/studio/settings/checks/{check_id}", { params: { path: { check_id: check } } })),
  });
}

/** Free disk space per disk (S-009). Read only. */
export function useDiskStatus() {
  return useQuery({
    queryKey: ["settings", "disks"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/system/status", { signal })),
    staleTime: 30_000,
  });
}
