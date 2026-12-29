"use client";

import { useEffect } from "react";

import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";
import { routeMessages } from "../messages";

/** A route failed. Says what happened in plain words; never shows a stack trace. */
export default function StudioError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const t = useT(routeMessages);
  useEffect(() => {
    // Logs stay in the browser console; the person sees the plain message below.
    console.error(error);
  }, [error]);
  return (
    <div role="alert" className="mx-auto flex w-full max-w-md flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
      <h2 className="text-lg font-semibold">{t("pageError")}</h2>
      <p className="text-sm text-muted-foreground">{t("pageErrorHint")}</p>
      <Button onClick={() => reset()}>{t("retry")}</Button>
    </div>
  );
}
