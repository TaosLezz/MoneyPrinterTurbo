"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect } from "react";

import { JOBS_EVENTS_URL, writeJobEvent, type JobEvent } from "@/lib/api/jobs";
import { useConnection } from "@/stores/connection";
import { useEventStream } from "./use-event-stream";

/**
 * The one shared SSE connection for jobs. Mount it once (in <Providers>).
 * Its open state goes to `useConnection`, which the job queries read to decide
 * whether to poll instead.
 */
export function useJobsStream(enabled = true): boolean {
  const queryClient = useQueryClient();
  const setStreamConnected = useConnection((state) => state.setStreamConnected);
  const onEvent = useCallback(
    (type: string, data: unknown) => {
      if (type !== "job" && type !== "removed" && type !== "snapshot") return;
      writeJobEvent(queryClient, { type, data } as JobEvent);
    },
    [queryClient],
  );
  const connected = useEventStream(enabled ? JOBS_EVENTS_URL : null, onEvent, [
    "job",
    "removed",
    "snapshot",
  ]);
  useEffect(() => {
    setStreamConnected(connected);
  }, [connected, setStreamConnected]);
  return connected;
}
