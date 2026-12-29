import type { Metadata } from "next";

import { TrendsPage } from "@/features/trends";

export const metadata: Metadata = { title: "Xu hướng" };

export default function Page() {
  return <TrendsPage />;
}
