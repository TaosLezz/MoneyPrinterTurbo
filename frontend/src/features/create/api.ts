"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import type { PlanIn, PlanOut, ProjectPage, QuickOut, StyleOut } from "@/lib/api/schema";
import { requestBody, type CreateInput } from "./state";

/** Types come from the generated schema (`pnpm gen:api`), never from hand-written copies. */
export type { StyleOut, PlanOut, QuickOut, ProjectPage };

export function useCreateOptions() {
  return useQuery({
    queryKey: ["create", "options"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/create/options", { signal })),
    staleTime: 30_000,
    retry: false,
  });
}

/** Live plan for the current input. Debounced so typing does not send a request per key. */
export function usePlan(input: CreateInput, enabled = true) {
  const debounced = useDebouncedValue(input, 400);
  const body: PlanIn = requestBody(debounced);
  return useQuery({
    queryKey: ["create", "plan", body],
    queryFn: ({ signal }) => unwrap(api.POST("/api/v1/studio/create/plan", { body, signal })),
    enabled: enabled && body.topic.length > 0,
    placeholderData: keepPreviousData,
    retry: false,
  });
}

export function useQuick() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ input, consent, idempotencyKey }: { input: CreateInput; consent: boolean; idempotencyKey: string }) =>
      unwrap(
        api.POST("/api/v1/studio/create/quick", {
          body: { ...requestBody(input), consent, idempotency_key: idempotencyKey },
        }),
      ),
    meta: { silent: true },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}

/** Recent projects. The list is `{projects, next_cursor, total}`. */
export function useRecentProjects() {
  return useQuery({
    queryKey: ["projects", "recent"],
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/studio/projects", { params: { query: { limit: 6 } }, signal })),
    staleTime: 15_000,
    retry: false,
  });
}
