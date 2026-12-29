import type { Metadata } from "next";

import { AnimePage } from "@/features/anime";

export const metadata: Metadata = { title: "Anime" };

export default function Page() {
  return <AnimePage />;
}
