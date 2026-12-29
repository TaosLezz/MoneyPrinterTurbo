import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";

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
    mutationFn: async ({ draft, revision }: { draft: Draft; revision: string }) => {
      const { changes, clear } = buildPatch(draft);
      return unwrap(api.PATCH("/api/v1/studio/settings", { body: { revision, changes, clear } }));
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: settingsKeys.values }),
  });
}
