import type { Metadata } from "next";

import { BatchPage } from "@/features/batch";
import { prefillFromParams } from "@/features/batch/prefill";

export const metadata: Metadata = { title: "Nhiều video từ một chủ đề" };

export default async function Page({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const params = await searchParams;
  const id = params.id;
  // ?batch= is the link the home page used before; the batch id lives in ?id=.
  const batch = typeof id === "string" ? id : typeof params.batch === "string" ? params.batch : undefined;
  return (
    <BatchPage
      id={batch && /^[0-9a-f]{32}$/.test(batch) ? batch : undefined}
      prefill={prefillFromParams(params)}
    />
  );
}
