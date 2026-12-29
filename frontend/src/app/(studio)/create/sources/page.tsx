import type { Metadata } from "next";

import { CreateSourcesPage } from "@/features/create-sources";

export const metadata: Metadata = { title: "Video từ nhiều nguồn" };

export default function Page() {
  return <CreateSourcesPage />;
}
