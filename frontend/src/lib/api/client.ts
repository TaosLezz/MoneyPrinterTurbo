import createClient from "openapi-fetch";

import type { paths } from "./schema";
import { ApiError, toApiError } from "./errors";
import { libMessages } from "../messages";

/**
 * Typed client. Paths, parameters and results come from the backend's OpenAPI
 * document: run `pnpm gen:api` after changing a Python route.
 */
export const api = createClient<paths>({
  // Marks our own requests; the proxy refuses changes from anywhere else (see proxy.ts).
  headers: { "x-requested-with": "studio" },
  baseUrl: typeof window === "undefined" ? "http://127.0.0.1" : window.location.origin,
  // Looked up at call time so that tests can replace it.
  fetch: (request) => globalThis.fetch(request),
});

api.use({
  onError({ error }) {
    if (error instanceof DOMException && error.name === "AbortError") return;
    return new ApiError(0, "network", libMessages.vi.network, libMessages.vi.networkHint);
  },
});

type Result<T> = { data?: T; error?: unknown; response: Response };

/** `const voice = await unwrap(api.GET("/api/v1/studio/voices"))`: the data, or an ApiError. */
export async function unwrap<T>(call: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await call;
  if (!response.ok || error !== undefined) throw toApiError(response.status, error);
  return data as T;
}
