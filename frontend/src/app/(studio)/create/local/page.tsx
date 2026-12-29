import type { Metadata } from "next";

import { CreateLocalPage } from "@/features/create-local";

export const metadata: Metadata = { title: "Studio Việt" };

export default function Page() {
  return <CreateLocalPage />;
}
