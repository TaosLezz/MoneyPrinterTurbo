"use client";

import { useQuery } from "@tanstack/react-query";

import { studioFetch } from "./http";
import type { components } from "./schema";

export const CAPABILITIES_PATH = "/api/v1/studio/system/capabilities";

/** One thing this machine can or cannot do: FFmpeg, a script writer, a voice engine. */
export type Capability = components["schemas"]["CapabilityOut"];

export function useCapabilities(enabled = true) {
  return useQuery({
    queryKey: ["system", "capabilities"],
    queryFn: async ({ signal }) =>
      (await studioFetch<components["schemas"]["Capabilities"]>(CAPABILITIES_PATH, { signal })).items,
    staleTime: 60_000,
    retry: false,
    enabled,
  });
}
