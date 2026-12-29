import type { Metadata } from "next";

import { ProductPage } from "@/features/product";

export const metadata: Metadata = { title: "Quảng cáo từ ảnh" };

export default function Page() {
  return <ProductPage />;
}
