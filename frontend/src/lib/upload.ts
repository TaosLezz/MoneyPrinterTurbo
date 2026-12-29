"use client";

import { ApiError, toApiError } from "./api/errors";
import { libMessages } from "./messages";

export type UploadProgress = { loaded: number; total: number; fraction: number };

/**
 * Uploads a file as multipart/form-data with progress and cancel.
 * The browser streams the file from disk; it is not read into memory here.
 * Resolves with the parsed JSON, or rejects with ApiError (cancel = AbortError).
 */
export function uploadFile<T>(
  url: string,
  file: File,
  options: {
    field?: string;
    fields?: Record<string, string>;
    signal?: AbortSignal;
    onProgress?: (progress: UploadProgress) => void;
  } = {},
): Promise<T> {
  const { field = "file", fields = {}, signal, onProgress } = options;
  return new Promise<T>((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException(libMessages.vi.uploadCancelled, "AbortError"));
      return;
    }
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    for (const [name, value] of Object.entries(fields)) form.append(name, value);
    form.append(field, file, file.name);

    const onAbort = () => xhr.abort();
    signal?.addEventListener("abort", onAbort, { once: true });
    const cleanup = () => signal?.removeEventListener("abort", onAbort);

    xhr.open("POST", url);
    xhr.setRequestHeader("Accept", "application/json");
    xhr.setRequestHeader("x-requested-with", "studio");
    xhr.upload.onprogress = (event) => {
      if (!onProgress) return;
      const total = event.lengthComputable ? event.total : file.size;
      onProgress({ loaded: event.loaded, total, fraction: total ? Math.min(1, event.loaded / total) : 0 });
    };
    xhr.onload = () => {
      cleanup();
      let body: unknown;
      try {
        body = xhr.responseText ? JSON.parse(xhr.responseText) : undefined;
      } catch {
        body = undefined;
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as T);
      else reject(toApiError(xhr.status, body));
    };
    xhr.onerror = () => {
      cleanup();
      reject(new ApiError(0, "network", libMessages.vi.uploadLost, libMessages.vi.uploadLostHint));
    };
    xhr.onabort = () => {
      cleanup();
      reject(new DOMException(libMessages.vi.uploadCancelled, "AbortError"));
    };
    xhr.send(form);
  });
}
