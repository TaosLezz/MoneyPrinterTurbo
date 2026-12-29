import { libMessages } from "../messages";

/** What the backend says when something fails (see app/studio/errors.py). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    /** Stable and in English. Branch on this, never on the message. */
    readonly code: string,
    message: string,
    /** What the person can do about it. May be empty. */
    readonly hint = "",
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const BY_STATUS: Record<number, [string, string]> = {
  0: ["network", libMessages.vi.network],
  400: ["invalid", libMessages.vi.invalid],
  401: ["unauthorized", libMessages.vi.unauthorized],
  404: ["not_found", libMessages.vi.notFound],
  413: ["too_large", libMessages.vi.tooLarge],
  503: ["backend_offline", libMessages.vi.backendOffline],
};

export function toApiError(status: number, body: unknown): ApiError {
  const [code, text] = BY_STATUS[status] ?? ["server_error", libMessages.vi.serverError];
  if (!body || typeof body !== "object") return new ApiError(status, code, text);
  const { message, data } = body as { message?: unknown; data?: unknown };
  const detail =
    data && typeof data === "object" && !Array.isArray(data)
      ? (data as { code?: unknown; hint?: unknown })
      : {};
  return new ApiError(
    status,
    typeof detail.code === "string" ? detail.code : code,
    typeof message === "string" && message ? message : text,
    typeof detail.hint === "string" ? detail.hint : "",
  );
}

export function asApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  return new ApiError(0, "unexpected", libMessages.vi.unexpected, "");
}
