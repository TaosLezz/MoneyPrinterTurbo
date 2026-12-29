"use client";

import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { uploadAsset, type UploadResult } from "./api";

export type LibraryItem = components["schemas"]["ItemDetail"];

/** The link `?items=<id>,<id>` from the library. Only short ids of the library's own form are read. */
const ITEM_ID = /^[A-Za-z0-9_-]{1,128}$/;
export const MAX_LIBRARY_ITEMS = 20;

export function parseItemIds(raw: string | null): string[] {
  if (!raw) return [];
  const ids = raw.split(",").map((id) => id.trim()).filter((id) => ITEM_ID.test(id));
  return [...new Set(ids)].slice(0, MAX_LIBRARY_ITEMS);
}

export type Preloaded = { uploads: UploadResult[]; skipped: number };

/**
 * Copies chosen library files into the page's own files: each one is downloaded from the API and uploaded as a material,
 * so the form keeps an upload id (the same as a file the person picked). Unknown ids, items without a picture or a video,
 * and items that cannot be downloaded are skipped and counted; nothing is sent to a provider.
 */
export async function preloadLibraryItems(ids: string[], signal: AbortSignal): Promise<Preloaded> {
  const uploads: UploadResult[] = [];
  let skipped = 0;
  for (const id of ids) {
    if (signal.aborted) break;
    let item: LibraryItem;
    try {
      item = (await unwrap(api.GET("/api/v1/studio/library/items/{asset_id}", { params: { path: { asset_id: id } }, signal }))) as LibraryItem;
    } catch {
      skipped += 1;
      continue;
    }
    const media = item.media;
    if (!media?.url || (media.kind !== "video" && media.kind !== "image")) {
      skipped += 1;
      continue;
    }
    try {
      const response = await fetch(media.url, { signal, credentials: "same-origin" });
      if (!response.ok) throw new Error(String(response.status));
      const blob = await response.blob();
      const file = new File([blob], media.name || item.title || "library-item", { type: media.mime || blob.type });
      uploads.push(await uploadAsset("material", file, signal, () => undefined));
    } catch {
      skipped += 1;
    }
  }
  return { uploads, skipped };
}
