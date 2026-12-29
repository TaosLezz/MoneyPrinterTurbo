import type { Metadata } from "next";

import { LibraryPage } from "@/features/library";

export const metadata: Metadata = { title: "Thư viện" };

export default function Page() {
  return <LibraryPage />;
}
