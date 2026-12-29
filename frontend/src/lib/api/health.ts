"use client";

import { useQuery } from "@tanstack/react-query";

import { studioFetch } from "./http";

export const HEALTH_PATH = "/api/v1/studio/system/health";

export type Health = { status: "ok" | "degraded"; version?: string };

/** Polls while the backend is unreachable, so the app recovers by itself. */
export function useBackendHealth() {
  return useQuery({
    queryKey: ["system", "health"],
    queryFn: ({ signal }) => studioFetch<Health>(HEALTH_PATH, { signal }),
    staleTime: 10_000,
    retry: false,
    refetchInterval: (query) => (query.state.status === "error" ? 3000 : 15_000),
  });
}
