import type { Metadata } from "next";

import { VoicesPage } from "@/features/voices";

export const metadata: Metadata = { title: "Giọng nói" };

export default function Page() {
  return <VoicesPage />;
}
