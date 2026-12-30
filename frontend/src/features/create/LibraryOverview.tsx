"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Button, Skeleton } from "@/components/ui";
import { MediaCard } from "@/components/ui/media";
import { useT } from "@/i18n";
import { api, unwrap } from "@/lib/api/client";
import { messages } from "./messages";

const kinds = ["video", "clip", "image", "speech", "audio", "script", "sub", "report"] as const;

export function LibraryOverview() {
  const t = useT(messages);
  const overview = useQuery({
    queryKey: ["create", "library"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/studio/library/overview", { signal })),
    refetchInterval: 30_000,
  });
  if (overview.isPending) return <Skeleton className="h-32 w-full" />;
  if (!overview.data) return (
    <div className="flex items-center gap-2 text-sm">
      {t("libraryError")}
      <Button size="sm" variant="secondary" onClick={() => void overview.refetch()}>{t("retryLibrary")}</Button>
    </div>
  );
  const { newest, exports, waiting, other, kinds: counts } = overview.data;
  const totals = [
    [t("distinct"), counts.find((row) => row.value === "video")?.count],
    [t("exportsCount"), exports], [t("otherAssets"), other], [t("awaiting"), waiting],
  ] as const;
  return (
    <section aria-labelledby="home-library" className="space-y-3 text-sm">
      <div className="flex items-center justify-between">
        <h3 id="home-library" className="font-medium">{t("libraryTitle")}</h3>
        <Link href="/library" className="py-2 text-accent hover:underline">{t("libraryLink")}</Link>
      </div>
      <dl className="flex flex-wrap gap-x-5 gap-y-2">
        {totals.map(([label, count]) => (
          <div key={label} className="flex gap-2">
            <dt className="text-muted-foreground">{label}</dt><dd className="font-mono">{count}</dd>
          </div>
        ))}
      </dl>
      <ul className="flex flex-wrap gap-x-4 gap-y-2 border-t border-border pt-3 text-muted-foreground">
        {counts.map(({ value, label, count }) => {
          const kind = kinds.find((k) => k === value);
          return <li key={value}><Link className="hover:underline" href={`/library?kind=${encodeURIComponent(value)}`}>
            {kind ? t(kind) : label} <span className="font-mono">{count}</span>
          </Link></li>;
        })}
      </ul>
      {newest.length ? (
        <>
          <h4 className="font-medium">{t("latestVideos")}</h4>
          <ul className="grid gap-3 sm:grid-cols-3">
            {newest.map((video) => (
              <li key={video.id} className="min-w-0">
                <Link href={`/library?item=${encodeURIComponent(video.id)}`} aria-label={video.title} className="block rounded-md hover:underline">
                  <MediaCard title={video.title} kind="video" poster={video.media?.poster} duration={video.duration} />
                </Link>
              </li>
            ))}
          </ul>
        </>
      ) : <p className="text-muted-foreground">{t("emptyLibrary")}</p>}
    </section>
  );
}
