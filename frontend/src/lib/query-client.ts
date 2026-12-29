import { QueryClient, QueryCache, MutationCache } from "@tanstack/react-query";

import { ApiError } from "@/lib/api/errors";
import { libMessages } from "@/lib/messages";

/**
 * Defaults for a LOCAL backend: it answers fast, so data is fresh for a short
 * time, retries are only for "cannot reach it" (network, 503), never for 4xx.
 * Background polls do not toast; only a user action reports its failure.
 */
export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (failureCount >= 2) return false;
  if (error instanceof ApiError) return error.status === 0 || error.status === 503;
  return false;
}

export type ErrorReporter = (error: ApiError, source: "mutation") => void;

export function makeQueryClient(report: ErrorReporter = () => {}) {
  return new QueryClient({
    queryCache: new QueryCache({
      // Reads never toast: background polls fail quietly, and each screen or the
      // backend banner shows its own error state. Only user actions report (below).
    }),
    mutationCache: new MutationCache({
      onError: (error, _variables, _context, mutation) => {
        // A mutation can opt out (for example, when the screen shows its own message).
        if (mutation.options.meta?.silent) return;
        report(toApi(error), "mutation");
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 5_000,
        gcTime: 5 * 60_000,
        retry: shouldRetry,
        retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 4000),
        refetchOnWindowFocus: false,
      },
      mutations: {
        retry: false,
      },
    },
  });
}

function toApi(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  return new ApiError(0, "unexpected", libMessages.vi.unexpected, "");
}

declare module "@tanstack/react-query" {
  interface Register {
    mutationMeta: { silent?: boolean };
  }
}
