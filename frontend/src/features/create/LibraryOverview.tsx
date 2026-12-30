"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useT } from "@/i18n";
import { api, unwrap } from "@/lib/api/client";
import { messages } from "./messages";

const kinds = ["video", "clip", "image", "speech", "audio", "script", "sub", "report"] as const;

/** One line: what the library holds. Kinds without anything stay away, and so does the whole line on a new machine. */
export function LibraryOverview() {
  const t = useT(messages);
  const overview = useQuery({
    queryKey: ["create", "library"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/library/overview", { signal })),
    refetchInterval: 30_000,
  });
  const held = overview.data?.kinds.filter((kind) => kind.count > 0) ?? [];
  if (!overview.data || held.length === 0) return null; // the library page itself says why it cannot be read
  const { exports, waiting } = overview.data;
  return (
    <section aria-labelledby="home-library" className="space-y-1 text-sm">
      <div className="flex items-center justify-between">
        <h3 id="home-library" className="font-medium">{t("libraryTitle")}</h3>
        <Link href="/library" className="inline-flex min-h-10 items-center text-accent hover:underline">{t("libraryLink")}</Link>
      </div>
      <ul className="flex flex-wrap gap-x-5 text-muted-foreground">
        {held.map(({ value, label, count }) => {
          const kind = kinds.find((k) => k === value);
          return (
            <li key={value}>
              <Link className="inline-flex min-h-10 items-center gap-1.5 hover:text-foreground hover:underline" href={`/library?kind=${encodeURIComponent(value)}`}>
                {kind ? t(kind) : label} <span className="font-mono text-foreground">{count}</span>
              </Link>
            </li>
          );
        })}
        {([[t("exportsCount"), exports], [t("awaiting"), waiting]] as const).filter(([, count]) => count > 0).map(([label, count]) => (
          <li key={label} className="inline-flex min-h-10 items-center gap-1.5">{label} <span className="font-mono text-foreground">{count}</span></li>
        ))}
      </ul>
    </section>
  );
}
