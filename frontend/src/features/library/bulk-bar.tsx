"use client";
import { mutationErrorText } from "@/features/mutation-error";
import * as React from "react";
import Link from "next/link";
import { Download, Film, GitCompare, X } from "lucide-react";
import { Button, buttonVariants, Dialog, DialogContent, ErrorState, Input, Skeleton } from "@/components/ui";
import { AudioPlayer, CompareVideos, type CompareItem } from "@/components/ui/media";
import { formatDuration, formatFileSize } from "@/lib/format";
import { useT } from "@/i18n";
import { useBulkTags, useLibraryCompare, downloadZip, type ItemDetail } from "./api";
import { messages } from "./messages";
import { canCompare, COMPARE_MAX, type Selection } from "./selection";

function parseTags(text: string): string[] {
  return text.split(",").map((t) => t.trim().slice(0, 60)).filter(Boolean).slice(0, 30);
}

export interface BulkBarProps {
  selection: Selection;
  loadedCount: number;
  onSelectAll: () => void;
  onClear: () => void;
  onOpen: (id: string) => void;
}

/** Appears when something is selected. Actions apply to the selection only. */
export function BulkBar({ selection, loadedCount, onSelectAll, onClear, onOpen }: BulkBarProps) {
  const t = useT(messages);
  const [tagText, setTagText] = React.useState("");
  const [comparing, setComparing] = React.useState(false);
  const [downloading, setDownloading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const bulk = useBulkTags();
  const count = selection.ids.length;
  if (count === 0) return null;

  const applyTags = () => {
    const add = parseTags(tagText);
    if (add.length === 0) return;
    bulk.mutate({ ids: selection.ids, add_tags: add, remove_tags: [] }, { onSuccess: () => setTagText("") });
  };

  const download = async () => {
    setDownloading(true);
    setError(null);
    try {
      await downloadZip(selection.ids);
    } catch {
      setError(t("retry"));
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div
      role="region"
      aria-label={t("selected", { count })}
      // On a phone it is one row at the bottom that scrolls sideways, so it never covers the list.
      className="z-10 flex items-center gap-2 border-border bg-background py-2 max-sm:fixed max-sm:inset-x-0 max-sm:bottom-0 max-sm:z-30 max-sm:overflow-x-auto max-sm:border-t max-sm:px-3 max-sm:pb-[max(0.5rem,env(safe-area-inset-bottom))] max-sm:*:shrink-0 sm:sticky sm:top-0 sm:flex-wrap sm:border-b sm:bg-background/95 sm:backdrop-blur sm:supports-[backdrop-filter]:bg-background/80"
    >
      <p className="mr-1 whitespace-nowrap text-sm font-medium text-foreground">{t("selected", { count })}</p>
      {loadedCount > count ? (
        <Button size="sm" variant="ghost" onClick={onSelectAll}>{t("selectAll")}</Button>
      ) : null}
      <Link
        href={`/create/sources?items=${encodeURIComponent(selection.ids.join(","))}`}
        className={buttonVariants({ variant: "secondary", size: "sm" })}
      >
        <Film className="size-4" aria-hidden />
        {t("useInVideo")}
      </Link>
      <Button size="sm" variant="secondary" icon={<Download className="size-4" aria-hidden />} loading={downloading} onClick={() => void download()}>
        {t("download")}
      </Button>
      <Button size="sm" variant="secondary" icon={<GitCompare className="size-4" aria-hidden />} disabled={!canCompare(selection)} title={canCompare(selection) ? undefined : t("compareHint")} onClick={() => setComparing(true)}>
        {t("compare")}
      </Button>
      <Button size="sm" variant="ghost" icon={<X className="size-4" aria-hidden />} onClick={onClear}>
        {t("clearSelection")}
      </Button>
      <form
        className="flex min-w-64 flex-1 items-center gap-2 sm:max-w-sm"
        onSubmit={(event) => {
          event.preventDefault();
          applyTags();
        }}
      >
        <Input
          size="sm"
          aria-label={t("bulkTags")}
          placeholder={t("bulkTagsPlaceholder")}
          value={tagText}
          onChange={(e) => setTagText(e.target.value)}
        />
        <Button size="sm" type="submit" variant="secondary" disabled={!tagText.trim()} loading={bulk.isPending}>
          {t("apply")}
        </Button>
      </form>
      {error ? <p role="alert" className="w-full text-sm text-danger">{error}</p> : null}
      {bulk.isError ? <p role="alert" className="w-full text-sm text-danger">{mutationErrorText(bulk.error)}</p> : null}
      <Dialog open={comparing} onOpenChange={setComparing}>
        <DialogContent title={t("comparing", { count })} className="max-w-5xl">
          {comparing ? <CompareBody ids={selection.ids} onOpen={(id) => { setComparing(false); onOpen(id); }} /> : null}
        </DialogContent>
      </Dialog>
    </div>
  );
}

type OpenVersion = Pick<BulkBarProps, "onOpen">;

function Version({ item, onOpen }: { item: ItemDetail } & OpenVersion) {
  const t = useT(messages);
  // The scanner joins QC sentences with newlines and stores one-based review numbers.
  const flagged = new Set(item.exports.flatMap((run) => run.flagged ? run.flagged.split(",").map(Number) : []));
  const hasReport = item.exports.some((run) => run.has_voice_report);
  return (
    <div className="flex min-w-0 flex-col gap-2 text-sm">
      {factsOf(item)}
      {item.body ? (
        <>
          {flagged.size > 0 ? (
            <p className="text-warning">{t("listenAgain", { numbers: [...flagged].sort((a, b) => a - b).join(", ") })}</p>
          ) : !hasReport ? <p className="text-muted-foreground">{t("noReport")}</p> : null}
          <details open>
            <summary className="cursor-pointer font-medium">{t("compareText")}</summary>
            <p className="mt-2 max-h-48 overflow-y-auto whitespace-pre-wrap break-words">
              {item.body.split("\n").map((line, index) => (
                <React.Fragment key={index}>
                  {index > 0 && "\n"}
                  {flagged.has(index + 1) ? <mark className="bg-transparent text-warning">{line}</mark> : line}
                </React.Fragment>
              ))}
            </p>
          </details>
        </>
      ) : <p className="text-muted-foreground">{t("noTranscript")}</p>}
      <Button size="sm" variant="secondary" className="w-fit" onClick={() => onOpen(item.id)}>{t("openVersion")}</Button>
    </div>
  );
}

function factsOf(item: ItemDetail): React.ReactNode {
  return (
    <dl className="flex flex-wrap gap-x-3 gap-y-1 font-mono text-xs tabular-nums text-muted-foreground">
      {item.kind !== "image" && item.duration != null ? <dd>{formatDuration(item.duration)}</dd> : null}
      {item.ratio ? <dd>{item.ratio}</dd> : null}
      {item.media?.size != null ? <dd>{formatFileSize(item.media.size)}</dd> : null}
      <dd className="font-sans">{item.voice || item.kind_label}</dd>
    </dl>
  );
}

/** Two to four items side by side. Videos share one play button and seek together. */
export function CompareBody({ ids, onOpen }: { ids: string[] } & OpenVersion) {
  const t = useT(messages);
  const query = useLibraryCompare(ids);
  if (!canCompare({ ids, anchor: null, focus: null })) return <p className="text-sm text-muted-foreground">{t("compareHint")}</p>;
  if (query.isPending) return <Skeleton className="h-64 w-full" />;
  if (query.isError) return <ErrorState title={t("errorTitle")} hint={t("errorHint")} onRetry={() => void query.refetch()} retryLabel={t("retry")} />;

  const items = query.data.items.slice(0, COMPARE_MAX);
  const videos = items.filter((i) => i.kind === "video" || i.kind === "clip");
  if (videos.length === items.length && items.every((i) => i.media)) {
    const compareItems: CompareItem[] = items.map((i) => ({ id: i.id, label: i.title, media: i.media!, facts: <Version item={i} onOpen={onOpen} /> }));
    return (
      <div className="min-w-0 overflow-x-auto">
        <CompareVideos items={compareItems} className={items.length === 2 ? "min-w-96" : items.length === 3 ? "min-w-xl" : "min-w-3xl"} />
      </div>
    );
  }
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {items.map((item) => (
        <figure key={item.id} className="flex min-w-0 flex-col gap-2 rounded-md border border-border p-3">
          <figcaption title={item.title} className="truncate text-sm font-medium text-foreground">{item.title}</figcaption>
          {item.media?.kind === "audio" ? <AudioPlayer media={item.media} variant="full" /> : null}
          {item.media?.kind === "image" ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={item.media.url} alt={item.title} className="max-h-72 w-full rounded-sm object-contain" />
          ) : null}
          <Version item={item} onOpen={onOpen} />
        </figure>
      ))}
    </div>
  );
}
