import type { Metadata } from "next";

import { CreatePage } from "@/features/create";

export const metadata: Metadata = { title: "Tạo video" };

export default function Page() {
  return <CreatePage />;
}
