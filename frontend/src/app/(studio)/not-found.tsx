"use client";

import Link from "next/link";
import { useT } from "@/i18n";
import { routeMessages } from "../messages";

export default function NotFound() {
  const t = useT(routeMessages);
  return (
    <div className="mx-auto flex w-full max-w-md flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
      <p className="font-mono text-sm text-muted-foreground">404</p>
      <h2 className="text-lg font-semibold">{t("notFound")}</h2>
      <Link href="/" className="text-sm text-accent underline-offset-4 hover:underline">{t("backHome")}</Link>
    </div>
  );
}
