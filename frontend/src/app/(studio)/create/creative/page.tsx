import type { Metadata } from "next";

import { CreativePage } from "@/features/creative";

export const metadata: Metadata = { title: "Phim hoạt hình AI" };

export default function Page() {
  return <CreativePage />;
}
