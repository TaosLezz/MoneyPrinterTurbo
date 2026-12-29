import type { Metadata } from "next";

import { SettingsPage } from "@/features/settings";

export const metadata: Metadata = { title: "Cài đặt" };

export default async function Page({ params }: { params: Promise<{ section: string }> }) {
  const { section } = await params;
  return <SettingsPage sectionId={section} />;
}
