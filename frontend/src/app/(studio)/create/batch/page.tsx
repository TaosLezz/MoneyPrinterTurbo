import type { Metadata } from "next";

import { BatchPage } from "@/features/batch";

export const metadata: Metadata = { title: "Nhiều video từ một chủ đề" };

export default async function Page({ searchParams }: { searchParams: Promise<{ id?: string }> }) {
  const { id } = await searchParams;
  return <BatchPage id={typeof id === "string" && /^[0-9a-f]{32}$/.test(id) ? id : undefined} />;
}
