"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { studioFetch } from "@/lib/api/http";
import { useJob } from "@/lib/api/jobs";
import type { components } from "@/lib/api/schema";
import { uploadFile, type UploadProgress } from "@/lib/upload";

export type ProductOptions = components["schemas"]["ProductOptions"];
export type ProductResult = components["schemas"]["ProductResult"];
export type ProductStart = components["schemas"]["ProductStart"];
export type UploadResult = components["schemas"]["UploadResult"];
export type Job = components["schemas"]["Job"];

const BASE = "/api/v1/studio/product";

export function useProductOptions() {
  return useQuery<ProductOptions>({
    queryKey: ["product", "options"],
    queryFn: ({ signal }) => studioFetch<ProductOptions>(`${BASE}/options`, { signal }),
    staleTime: 15_000,
  });
}

export function useProductHistory() {
  return useQuery<ProductResult[]>({
    queryKey: ["product", "history"],
    queryFn: ({ signal }) => studioFetch<ProductResult[]>(`${BASE}/history`, { signal }),
    placeholderData: keepPreviousData,
  });
}

export function useProductResult(id: string | null) {
  return useQuery<ProductResult>({
    queryKey: ["product", "result", id],
    queryFn: ({ signal }) => studioFetch<ProductResult>(`${BASE}/results/${encodeURIComponent(id ?? "")}`, { signal }),
    enabled: Boolean(id),
  });
}

export function useStartAd() {
  const qc = useQueryClient();
  return useMutation({
    meta: { silent: true },
    mutationFn: (input: ProductStart) => studioFetch<Job>(`${BASE}/start`, { method: "POST", json: input }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });
}

/** One ad run, followed through the job stream: stage and frames as the engine reports them. */
export function useAdJob(jobId: string | null) {
  return useJob(jobId, { streamConnected: false });
}

/** Sends the photo as a durable upload (purpose product_photo). Returns the upload record. */
export function uploadPhoto(file: File, options: { signal: AbortSignal; onProgress: (p: UploadProgress) => void }) {
  return uploadFile<UploadResult>("/api/v1/studio/uploads/product_photo", file, { field: "file", ...options });
}

export function localOf(jobId: string): string {
  return jobId.slice(jobId.indexOf(":") + 1);
}

export function resultIdOf(job: Job): string | null {
  const name = job.outputs[0]?.name;
  return name ? name.replace(/\.mp4$/, "") : null;
}
