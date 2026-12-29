import type { Metadata } from "next";

import { QueuePage } from "@/features/queue";

export const metadata: Metadata = { title: "Hàng đợi" };

export default function Page() {
  return <QueuePage />;
}
