import type { Metadata } from "next";
import { MediaGallery } from "./MediaGallery";

export const metadata: Metadata = {
  title: "Thư viện thiết kế: media",
  robots: { index: false, follow: false },
};

export default function MediaDesignPage() {
  return (
    <main className="mx-auto flex w-full min-w-0 max-w-5xl flex-col gap-6 p-4 sm:p-8">
      <h1 className="text-2xl font-semibold">Media</h1>
      <p className="text-sm text-muted-foreground">Trang nội bộ. Thành phần phát, chọn và theo dõi tệp media.</p>
      <MediaGallery />
    </main>
  );
}
