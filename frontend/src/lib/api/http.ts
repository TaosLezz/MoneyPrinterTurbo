import { ApiError, toApiError } from "./errors";
import { libMessages } from "../messages";

/**
 * Typed-by-hand JSON call to the same-origin proxy, for routes that are not yet in
 * the generated schema. Prefer `api` from ./client once `pnpm gen:api` has them.
 * Errors are always ApiError (stable `code`, Vietnamese message).
 */
export async function studioFetch<T>(
  path: string,
  init: RequestInit & { json?: unknown } = {},
): Promise<T> {
  const { json, headers, ...rest } = init;
  const finalHeaders = new Headers(headers);
  let body = rest.body;
  if (json !== undefined) {
    finalHeaders.set("Content-Type", "application/json");
    body = JSON.stringify(json);
  }
  finalHeaders.set("Accept", "application/json");
  // The proxy asks state-changing requests from this app to carry this header.
  finalHeaders.set("x-requested-with", "studio");
  let response: Response;
  try {
    response = await fetch(path, { ...rest, body, headers: finalHeaders });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "network", libMessages.vi.network, libMessages.vi.networkHint);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => undefined);
    throw toApiError(response.status, body);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
