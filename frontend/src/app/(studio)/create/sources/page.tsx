import type { Metadata } from "next";

import { CreateSourcesPage } from "@/features/create-sources";

export const metadata: Metadata = { title: "Nguồn và dịch vụ gốc" };

export default function Page() {
  return <CreateSourcesPage />;
}
