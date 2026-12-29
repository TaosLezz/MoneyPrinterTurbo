import type { Metadata } from "next";

import { SettingsPage } from "@/features/settings";

export const metadata: Metadata = { title: "Cài đặt" };

export default function Page() {
  return <SettingsPage sectionId="general" />;
}
