"use client";

import { useJobs } from "@/lib/api/jobs";
import { useConnection } from "@/stores/connection";

/** Running and queued jobs, for the sidebar badge and the top bar indicator. */
export function useActiveJobs() {
  const streamConnected = useConnection((state) => state.streamConnected);
  return useJobs({ state: "active" }, { streamConnected });
}
