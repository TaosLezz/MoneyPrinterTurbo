import type { Metadata } from "next";

import { AnalysisPage } from "@/features/analysis";

export const metadata: Metadata = { title: "Phân tích video mẫu" };

export default function Page() {
  return <AnalysisPage />;
}
