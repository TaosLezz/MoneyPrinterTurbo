"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type VoiceOut = components["schemas"]["VoiceOut"];
export type VoicePage = components["schemas"]["VoicePage"];
export type VoicesPrefs = components["schemas"]["PrefsOut"];
export type PreviewJob = components["schemas"]["PreviewJobOut"];
export type ProviderRow = components["schemas"]["app__controllers__studio__voices__ProviderOut"];
export type ReferenceRow = components["schemas"]["ReferenceOut"];
export type ProfileRow = components["schemas"]["ProfileOut"];

const PAGE = 200;

/** Every voice, all pages, so the facet counts are true. Capped at 40 pages as a guard. */
export function useAllVoices(enabled = true) {
  return useQuery({
    enabled,
    queryKey: ["voices", "all"],
    queryFn: async ({ signal }) => {
      const items: VoiceOut[] = [];
      let total = Infinity;
      for (let page = 1; items.length < total && page <= 40; page++) {
        const data: VoicePage = await unwrap(api.GET("/api/v1/studio/voices", { params: { query: { size: PAGE, page } }, signal }));
        items.push(...data.items);
        total = data.total;
        if (data.items.length === 0) break;
      }
      return { items, total: items.length, refreshedAt: null as string | null };
    },
  });
}

export function useVoicePrefs() {
  return useQuery<VoicesPrefs>({
    queryKey: ["voices", "prefs"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/voices/prefs", { signal })),
  });
}

export function useSetFavourite() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ voiceId, favourite }: { voiceId: string; favourite: boolean }) =>
      unwrap(api.PUT("/api/v1/studio/voices/{voice_id}/favourite", { params: { path: { voice_id: voiceId } }, body: { favourite } })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["voices"] }),
  });
}

export function useRememberVoice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (voiceId: string) => unwrap(api.POST("/api/v1/studio/voices/{voice_id}/recent", { params: { path: { voice_id: voiceId } } })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["voices", "prefs"] }),
  });
}

export function useProviders() {
  return useQuery({
    queryKey: ["voices", "providers"],
    queryFn: async ({ signal }) => (await unwrap(api.GET("/api/v1/studio/voices/providers", { signal }))).items,
  });
}

export function useReferences() {
  return useQuery({
    queryKey: ["voices", "references"],
    queryFn: async ({ signal }) => (await unwrap(api.GET("/api/v1/studio/voices/references", { signal }))).items,
  });
}

export function useProfiles() {
  return useQuery({
    queryKey: ["voices", "profiles"],
    queryFn: async ({ signal }) => (await unwrap(api.GET("/api/v1/studio/voices/profiles", { signal }))).items,
  });
}

/** Poll a preview or comparison job until it is finished. The server keeps results, so a reload keeps them too. */
export function useVoiceJob(jobId: string | null) {
  return useQuery<PreviewJob>({
    queryKey: ["voices", "job", jobId],
    enabled: Boolean(jobId),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/voices/previews/{job_id}", { params: { path: { job_id: jobId! } }, signal })),
    refetchInterval: (q) => {
      const s = q.state.data?.state;
      return s === "done" || s === "failed" || s === "cancelled" || s === "interrupted" ? false : 1200;
    },
  });
}

export function usePreview() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: { voice_id: string; text: string; consent?: boolean }) =>
      unwrap(api.POST("/api/v1/studio/voices/preview", { body: { consent: false, params: {}, ...body } })),
  });
}

/** Mixed comparison: local and cloud jobs read together from one endpoint. */
export function useCompareResults(jobIds: string[]) {
  return useQuery({
    queryKey: ["voices", "compare", jobIds],
    enabled: jobIds.length > 0,
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/voices/compare/results", { params: { query: { jobs: jobIds.join(",") } }, signal })),
    refetchInterval: (q) => {
      const s = q.state.data?.state;
      return s === "done" || s === "failed" || s === "cancelled" || s === "interrupted" ? false : 1200;
    },
  });
}

export function useCompare() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: { voice_ids: string[]; text: string; consent?: boolean }) =>
      unwrap(api.POST("/api/v1/studio/voices/compare", { body: { consent: false, ...body } })),
  });
}

export function useAssignVoice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ characterId, voiceId, revision }: { characterId: string; voiceId: string; revision: number }) =>
      unwrap(
        api.PATCH("/api/v1/studio/characters/{character_id}", {
          params: { path: { character_id: characterId } },
          body: { voice_id: voiceId, revision },
        }),
      ),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["characters"] }),
  });
}

export function useCreateProfile() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: components["schemas"]["ProfileIn"]) => unwrap(api.POST("/api/v1/studio/voices/profiles", { body })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["voices"] }),
  });
}
