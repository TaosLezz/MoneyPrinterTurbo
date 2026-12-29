import type { Metadata } from "next";

import { SitcomPage } from "@/features/sitcom";

export const metadata: Metadata = { title: "Sitcom" };

export default function Page() {
  return <SitcomPage />;
}
