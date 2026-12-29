import type { Metadata } from "next";

import { BatchPage } from "@/features/batch";

export const metadata: Metadata = { title: "Nhiều video từ một chủ đề" };

export default function Page() {
  return <BatchPage />;
}
