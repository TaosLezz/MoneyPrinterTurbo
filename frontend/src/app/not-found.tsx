import type { Metadata } from "next";

import { AppShell } from "@/components/layout/app-shell";
import NotFoundContent from "./(studio)/not-found";

export const metadata: Metadata = { title: "Không tìm thấy trang" };

/** Addresses outside every route keep the navigation, so the way back is always in sight. */
export default function NotFound() {
  return (
    <AppShell>
      <NotFoundContent />
    </AppShell>
  );
}
