"use client";

import { useQuery } from "@tanstack/react-query";

import { studioFetch } from "./http";

export const CAPABILITIES_PATH = "/api/v1/studio/system/capabilities";

/** What this machine can do (models, tools, keys present). Shape is owned by the backend. */
export type Capabilities = {
  engines: Record<string, { available: boolean; reason?: string }>;
  gpu: "none" | "cuda" | "mps" | "other" | "unknown";
  platform: "macos" | "windows" | "linux" | "unknown";
};

export function useCapabilities() {
  return useQuery({
    queryKey: ["system", "capabilities"],
    queryFn: ({ signal }) => studioFetch<Capabilities>(CAPABILITIES_PATH, { signal }),
    staleTime: 60_000,
    retry: false,
  });
}
