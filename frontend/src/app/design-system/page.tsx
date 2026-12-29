import type { Metadata } from "next";
import { DesignSystemContent } from "./client-content";

export const metadata: Metadata = {
  title: "Thư viện thiết kế",
  robots: { index: false, follow: false },
};

export default function DesignSystemPage() {
  return <DesignSystemContent />;
}
