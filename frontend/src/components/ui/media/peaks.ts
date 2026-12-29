import type { MediaRef } from "./types";
import { uiMessages } from "../messages";

const MEDIA_PREFIX = "/api/v1/studio/media/";

/**
 * Peaks route for a media file, derived from its media.url:
 * /api/v1/studio/media/<root>/<path> → /api/v1/studio/media/peaks/<root>/<path>?n=<n>.
 * Returns null when the URL is not a studio media URL.
 */
export function peaksUrl(media: Pick<MediaRef, "url">, n = 200): string | null {
  if (!media.url.startsWith(MEDIA_PREFIX)) return null;
  const rest = media.url.slice(MEDIA_PREFIX.length);
  if (rest.startsWith("peaks/")) return null;
  return `${MEDIA_PREFIX}peaks/${rest}?n=${Math.max(10, Math.min(2000, Math.round(n)))}`;
}

/** Fetches peaks. Returns null when the route is missing or the answer is not a list of numbers. */
export async function fetchPeaks(media: Pick<MediaRef, "url">, n = 200, signal?: AbortSignal): Promise<number[] | null> {
  const url = peaksUrl(media, n);
  if (!url) return null;
  try {
    const response = await fetch(url, { signal, headers: { Accept: "application/json" } });
    if (!response.ok) return null;
    const data: unknown = await response.json();
    if (!Array.isArray(data) || data.length === 0) return null;
    if (!data.every((v) => typeof v === "number" && Number.isFinite(v))) return null;
    return (data as number[]).map((v) => Math.min(1, Math.max(0, Math.abs(v))));
  } catch (error) {
    if (signal?.aborted) return null;
    void error;
    return null;
  }
}

/** Name of a media kind, Vietnamese (no interface language outside React). */
export const KIND_LABEL: Record<MediaRef["kind"], string> = {
  video: uiMessages.vi.kindVideo,
  audio: uiMessages.vi.kindAudio,
  image: uiMessages.vi.kindImage,
  text: uiMessages.vi.kindText,
  file: uiMessages.vi.kindFile,
};
