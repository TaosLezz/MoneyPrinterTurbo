import type { Metadata } from "next";

import { ScriptsPage } from "@/features/scripts";

export const metadata: Metadata = { title: "Kịch bản" };

export default function Page() {
  return <ScriptsPage />;
}
