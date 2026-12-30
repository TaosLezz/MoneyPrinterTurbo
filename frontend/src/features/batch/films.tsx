"use client";

import { ArrowUpRight, Check, ChevronLeft, ChevronRight, Download, Play } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button, buttonVariants, Dialog, DialogContent, DialogTrigger } from "@/components/ui";
import { CompareVideos, formatDuration, Thumbnail, VideoPlayer, type MediaRef } from "@/components/ui/media";
import { useT } from "@/i18n";
import type { BatchDetail, BatchItem } from "./api";
import { messages } from "./messages";

type Film = BatchItem & { film: MediaRef };

export function finished(item: BatchItem): item is Film {
  return item.state === "done" && Boolean(item.film?.url);
}

function projectUrl(engine: string, item: Film) {
  let id = item.child_id;
  if (engine === "creative") {
    // Creative projects use request~idea, while the batch stores only the request.
    const folder = item.film.url.split("/").at(-2);
    if (folder) id += `~${decodeURIComponent(folder)}`;
  }
  const source = engine === "local" ? "vietnamese" : engine === "series" ? "creative" : engine;
  return `/projects/${encodeURIComponent(`${source}:${id}`)}`;
}

function Facts({ item }: { item: Film }) {
  const t = useT(messages);
  const { width, height, duration } = item.film;
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-muted-foreground [overflow-wrap:anywhere]">
      {duration != null && <span className="font-mono">{formatDuration(duration)}</span>}
      {width && height ? <span className="font-mono">{width} × {height}</span> : null}
      {item.voice && <span>{t("voice")}: {item.voice}</span>}
      {item.provider && <span>{t("provider")}: {item.provider}</span>}
      {item.style && <span>{item.style}</span>}
      {item.score != null && <span>{t("score")}: <span className="font-mono">{item.score}</span></span>}
    </div>
  );
}

export function Script({ item }: { item: BatchItem }) {
  const t = useT(messages);
  return item.script ? (
    <details className="text-sm">
      <summary className="min-h-10 cursor-pointer py-2 text-muted-foreground hover:text-foreground">{t("scriptTitle")}</summary>
      <p className="whitespace-pre-line leading-6 [overflow-wrap:anywhere]">{item.script}</p>
    </details>
  ) : null;
}

export function Preview({ batch, films, initial, header }: {
  batch: BatchDetail; films: Film[]; initial: Film; header?: boolean;
}) {
  const t = useT(messages);
  const [number, setNumber] = useState(initial.n);
  const item = films.find((film) => film.n === number) ?? initial;
  const index = films.indexOf(item);
  const url = projectUrl(batch.engine, item);
  const aspect = aspectOf(batch);
  return (
    <Dialog onOpenChange={(open) => { if (open) setNumber(initial.n); }}>
      <DialogTrigger asChild>
        {header ? <Button variant="primary" icon={<Play aria-hidden />}>{t("watch")}</Button> : (
          <button type="button" aria-label={t("preview", { n: initial.n, idea: initial.idea })}
            className="group relative block w-full rounded-lg focus-visible:ring-2 focus-visible:ring-ring">
            <span aria-hidden className="block">
              <Thumbnail kind="video" aspect={aspect} alt="" src={initial.film.poster} className="rounded-lg" />
            </span>
            <span className="absolute bottom-2 left-2 flex size-9 items-center justify-center rounded-full bg-background text-foreground group-hover:bg-elevated">
              <Play aria-hidden className="size-4 fill-current" />
            </span>
          </button>
        )}
      </DialogTrigger>
      <DialogContent title={t("ideaRow", { n: item.n })} description={item.idea}
        className="w-[min(94vw,52rem)] max-h-[94dvh] gap-3 p-4 [overflow-wrap:anywhere] [&_h2+p]:line-clamp-2"
        footer={<>
          <Button size="sm" variant="ghost" icon={<ChevronLeft aria-hidden />} disabled={!index}
            onClick={() => setNumber(films[index - 1].n)}>{t("previous")}</Button>
          <Button size="sm" variant="ghost" icon={<ChevronRight aria-hidden />} disabled={index === films.length - 1}
            onClick={() => setNumber(films[index + 1].n)}>{t("next")}</Button>
          <a href={item.film.download} download className={buttonVariants({ variant: "secondary", size: "sm" })}>
            <Download aria-hidden />{t("download")}
          </a>
          <Link href={url} className={buttonVariants({ variant: "primary", size: "sm" })}>
            {t("project")}<ArrowUpRight aria-hidden />
          </Link>
        </>}>
        <div aria-live="polite" className="sr-only">{item.idea}</div>
        <VideoPlayer key={item.film.url} media={item.film} poster={item.film.poster} label={item.idea} showDownload={false}
          className={!item.film.width && aspect < 1 ? "[&>div:first-child]:aspect-[9/16]! [&>div:first-child]:max-w-[30dvh]!" : undefined} />
        <Facts item={item} />
      </DialogContent>
    </Dialog>
  );
}

function aspectOf(batch: BatchDetail) {
  const ratio = batch.options.aspect_ratio;
  return ratio === "9:16" ? 9 / 16 : ratio === "1:1" ? 1 : 16 / 9;
}

export function FilmGrid({ batch, films }: { batch: BatchDetail; films: Film[] }) {
  const t = useT(messages);
  const [picked, setPicked] = useState<number[]>([]);
  const selected = films.filter((item) => picked.includes(item.n));
  const ratio = batch.options.aspect_ratio;
  const aspect = aspectOf(batch);
  const columns = aspect < 1 ? "grid-cols-2 sm:grid-cols-3 xl:grid-cols-5"
    : aspect === 1 ? "grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" : "grid-cols-1 sm:grid-cols-2 xl:grid-cols-3";
  const toggle = (n: number) => setPicked((prev) => prev.includes(n) ? prev.filter((i) => i !== n) : [...prev.slice(-1), n]);

  return (
    <>
      <ol className={`grid items-start gap-x-3 gap-y-6 sm:gap-x-5 ${columns}`}>
        {films.map((item) => {
          const active = picked.includes(item.n);
          return (
            <li key={item.n} className="min-w-0 scroll-mb-24 [overflow-wrap:anywhere]">
              <Preview initial={item} films={films} batch={batch} />
              <div className="mt-3 flex items-baseline gap-2">
                <span className="shrink-0 font-mono text-xs whitespace-nowrap text-muted-foreground">{String(item.n).padStart(2, "0")}</span>
                <h3 id={`film-title-${item.n}`} className="line-clamp-2 min-h-10 text-sm font-medium leading-5">{item.idea}</h3>
              </div>
              <p className="mt-1 truncate text-xs text-muted-foreground">
                <span className="text-success">{t("itemStateDone")}</span> · {item.score != null
                  ? <>{t("score")}: <span className="font-mono">{item.score}</span></>
                  : item.voice || item.provider || ratio}
              </p>
              <Button variant={active ? "primary" : "secondary"} size="sm" className="mt-3 w-full scroll-mb-24 px-1"
                icon={active ? <Check aria-hidden /> : undefined} aria-describedby={`film-title-${item.n}`} aria-pressed={active} onClick={() => toggle(item.n)}>
                {active ? t("picked") : t("pick")}
              </Button>
              <details className="mt-1 text-sm">
                <summary className="min-h-10 cursor-pointer py-2 text-muted-foreground hover:text-foreground">{t("editIdea")}</summary>
                <p>{item.idea}</p>
                {item.hook && <p className="mt-1 text-muted-foreground">{item.hook}</p>}
              </details>
              <Script item={item} />
            </li>
          );
        })}
      </ol>
      {selected.length === 2 ? (
        <div className="fixed inset-x-0 bottom-0 z-20 flex flex-wrap items-center justify-center gap-2 border-t border-border bg-surface px-3 py-3 text-sm md:left-(--sidebar-width) sm:gap-4">
          <span role="status">{t("selectedPair")}</span>
          <Dialog>
            <DialogTrigger asChild><Button variant="primary" size="sm">{t("compare")}</Button></DialogTrigger>
            <DialogContent title={t("compare")} description={batch.topic}
              className="max-h-[94dvh] w-[min(94vw,64rem)] gap-3 p-4 [overflow-wrap:anywhere] [&_h2+p]:line-clamp-2">
              <CompareVideos className="max-sm:[&>div:first-child]:grid-cols-1! [&_video]:aspect-auto [&_video]:h-[45dvh] max-sm:[&_video]:h-[20dvh] max-sm:[&>div:nth-child(2)]:order-first [&_figcaption>span]:whitespace-normal [&_figcaption>span]:line-clamp-2"
                items={selected.map((item) => ({
                  id: String(item.n), label: item.idea, media: item.film, facts: <Facts item={item} />,
                }))} />
            </DialogContent>
          </Dialog>
          <Button variant="ghost" size="sm" onClick={() => setPicked([])}>{t("clearSelection")}</Button>
        </div>
      ) : films.length > 1 ? <p className="text-sm text-muted-foreground">{t("compareHint")}</p> : null}
    </>
  );
}
