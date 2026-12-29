import type { Metadata } from "next";

import { HistoryPage } from "@/features/history";

export const metadata: Metadata = { title: "Lịch sử" };

export default function Page() {
  return <HistoryPage />;
}
