import type { Metadata } from "next";

import { CharactersPage } from "@/features/characters";

export const metadata: Metadata = { title: "Nhân vật" };

export default function Page() {
  return <CharactersPage />;
}
