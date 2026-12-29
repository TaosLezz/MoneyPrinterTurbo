"use client";

import { useT } from "@/i18n";
import { routeMessages } from "../messages";

/** Shown while a route loads. Shaped like a page, not a spinner. */
export default function Loading() {
  const t = useT(routeMessages);
  return (
    <div role="status" aria-label={t("loading")} className="mx-auto w-full max-w-5xl animate-pulse space-y-4 p-6">
      <div className="h-7 w-48 rounded-md bg-elevated" />
      <div className="h-4 w-80 max-w-full rounded-md bg-elevated" />
      <div className="grid gap-3 pt-4 sm:grid-cols-2 xl:grid-cols-3">
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="h-28 rounded-lg border border-border bg-surface" />
        ))}
      </div>
    </div>
  );
}
