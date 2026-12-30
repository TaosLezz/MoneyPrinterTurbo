"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

export type CharacterOut = components["schemas"]["CharacterOut"];
export type CastOut = components["schemas"]["CastOut"];
export type CharacterIn = components["schemas"]["CharacterIn"];
export type CharacterPatch = components["schemas"]["CharacterPatch"];
export type CastResultOut = components["schemas"]["CastResultOut"];
export type CastJobOut = components["schemas"]["CastJobOut"];
export type AuditionStatusOut = components["schemas"]["AuditionStatusOut"];
export type RoleCast = components["schemas"]["RoleCast"];
export type RoleIn = components["schemas"]["RoleIn"];

/** Revision conflict: someone else changed the list (409). The screen reloads and asks to try again. */
export function isRevisionConflict(error: unknown): boolean {
  return typeof error === "object" && error !== null && (error as { code?: unknown }).code === "revision_conflict";
}

export function useCharacters() {
  return useQuery<CastOut>({
    queryKey: ["characters", "list"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/characters", { signal })),
  });
}

export function useSaveCharacter() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: async (input: { id: string | null; revision: number; fields: Omit<CharacterIn, "revision"> | Omit<CharacterPatch, "revision"> }) => {
      if (input.id === null) {
        return unwrap(api.POST("/api/v1/studio/characters", { body: { revision: input.revision, ...(input.fields as Omit<CharacterIn, "revision">) } }));
      }
      return unwrap(api.PATCH("/api/v1/studio/characters/{character_id}", { params: { path: { character_id: input.id } }, body: { revision: input.revision, ...(input.fields as Omit<CharacterPatch, "revision">) } }));
    },
    onSettled: () => void qc.invalidateQueries({ queryKey: ["characters"] }),
  });
}

export function useDeleteCharacter() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: ({ id, revision }: { id: string; revision: number }) =>
      unwrap(api.DELETE("/api/v1/studio/characters/{character_id}", { params: { path: { character_id: id }, query: { revision } } })),
    onSettled: () => void qc.invalidateQueries({ queryKey: ["characters"] }),
  });
}

/** Rules run at once. Audition returns a job id that is polled until it is done. */
export function useCast() {
  return useMutation({
    meta: { silent: true },
    mutationFn: (body: components["schemas"]["CastIn"]) => unwrap(api.POST("/api/v1/studio/characters/cast", { body })),
  });
}

export function useCastJob(jobId: string | null) {
  return useQuery<AuditionStatusOut>({
    queryKey: ["characters", "cast-job", jobId],
    enabled: Boolean(jobId),
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/characters/cast/{job_id}", { params: { path: { job_id: jobId! } }, signal })),
    refetchInterval: (q) => {
      const s = q.state.data?.state;
      return s === "done" || s === "failed" || s === "cancelled" || s === "interrupted" ? false : 1500;
    },
  });
}
