"use client";

import { useEffect } from "react";

import { Button } from "@/components/ui/button";

/** A route failed. Says what happened in plain words; never shows a stack trace. */
export default function StudioError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    // Logs stay in the browser console; the person sees the plain message below.
    console.error(error);
  }, [error]);
  return (
    <div role="alert" className="mx-auto flex w-full max-w-md flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
      <h2 className="text-lg font-semibold">Trang này gặp lỗi.</h2>
      <p className="text-sm text-muted-foreground">Thử tải lại. Dữ liệu đã lưu không bị mất.</p>
      <Button onClick={() => reset()}>Thử lại</Button>
    </div>
  );
}
