"use client";
import { mutationErrorText } from "@/features/mutation-error";
import * as React from "react";
import { ArrowLeft, Download, RotateCcw, X } from "lucide-react";
import { Button, buttonVariants, EmptyState, ErrorState, Input, Skeleton } from "@/components/ui";
import { AudioPlayer, VideoPlayer } from "@/components/ui/media";
import { ApiError } from "@/lib/api/errors";
import { formatDateTime, formatDuration, formatFileSize } from "@/lib/format";
import { useT } from "@/i18n";
import { useLibraryItem, usePatchTags, useRetryItem, useLibraryReport, useRevealItem, type ItemDetail, type Run } from "./api";
import { messages } from "./messages";

export interface DetailsPaneProps {
  id: string | null;
  onClose: () => void;
  onNavigate: (id: string) => void;
}

function parseTags(text: string): string[] {
  return text
    .split(",")
    .map((tag) => tag.trim().slice(0, 60))
    .filter(Boolean)
    .slice(0, 30);
}

export function DetailsPane({ id, onClose, onNavigate }: DetailsPaneProps) {
  const t = useT(messages);
  return (
    <>
      {id ? (
        <div className="flex px-5 pt-3 xl:justify-end">
          <Button size="sm" variant="ghost" className="min-h-10 xl:hidden" onClick={onClose} icon={<ArrowLeft className="size-4" aria-hidden />}>
            {t("detailBack")}
          </Button>
          <Button size="icon" variant="ghost" className="hidden xl:inline-flex" aria-label={t("close")} onClick={onClose}>
            <X className="size-4" aria-hidden />
          </Button>
        </div>
      ) : null}
      <DetailsContent id={id} onNavigate={onNavigate} />
    </>
  );
}

function DetailsContent({ id, onNavigate }: Omit<DetailsPaneProps, "onClose">) {
  const t = useT(messages);
  const query = useLibraryItem(id);

  if (!id) {
    return (
      <div className="flex h-full items-center justify-center p-6">
        <p className="max-w-xs text-center text-sm text-muted-foreground">{t("detailEmpty")}</p>
      </div>
    );
  }

  if (query.isPending) {
    return (
      <div className="flex flex-col gap-4 p-5" aria-busy="true">
        <Skeleton className="aspect-video w-full" />
        <Skeleton className="h-5 w-2/3" />
        <Skeleton className="h-4 w-1/2" />
        <Skeleton className="h-24 w-full" />
      </div>
    );
  }

  if (query.isError) {
    const offline = query.error instanceof ApiError && query.error.status === 0;
    return (
      <div className="p-5">
        <ErrorState
          title={offline ? t("offlineTitle") : t("detailError")}
          cause={query.error instanceof ApiError ? query.error.message : undefined}
          onRetry={() => void query.refetch()}
          retryLabel={t("retry")}
        />
      </div>
    );
  }

  return <DetailsBody key={id} item={query.data} onNavigate={onNavigate} />;
}

function DetailsBody({ item, onNavigate }: { item: ItemDetail; onNavigate: (id: string) => void }) {
  const t = useT(messages);
  const patch = usePatchTags(item.id);
  const retry = useRetryItem(item.id);
  const reveal = useRevealItem(item.id);
  const [draft, setDraft] = React.useState("");
  const [saved, setSaved] = React.useState(false);
  const media = item.media ?? null;
  const readable = item.locations.filter((l) => l.online).length;

  const addTags = () => {
    const add = parseTags(draft);
    if (add.length === 0) return;
    patch.mutate({ add_tags: add, remove_tags: [] }, { onSuccess: () => { setDraft(""); setSaved(true); } });
  };

  return (
    <div className="flex min-h-0 flex-col gap-5 p-5">
      <div className="min-w-0">
        <p className="text-xs text-muted-foreground">{item.kind_label}</p>
        <h2 title={item.title} className="truncate text-base font-medium leading-6 text-foreground">{item.title}</h2>
      </div>

      {media ? (
        media.kind === "video" ? (
          <VideoPlayer media={media} poster={media.poster} label={item.title} />
        ) : media.kind === "audio" ? (
          <AudioPlayer media={media} variant="full" />
        ) : media.kind === "image" ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={media.url} alt={item.title} className="max-h-[50vh] w-full rounded-md object-contain bg-surface" />
        ) : null
      ) : (
        <EmptyState title={t("unavailable")} description={t("unavailableHint")} />
      )}

      {!item.online ? <p className="text-sm text-warning">{t("unavailable")}</p> : null}

      <section aria-labelledby="lib-facts" className="flex flex-col gap-2">
        <h3 id="lib-facts" className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{t("facts")}</h3>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
          {item.kind !== "image" && item.duration != null ? <Fact label={t("factDuration")} value={formatDuration(item.duration)} mono /> : null}
          <Fact label={t("factRatio")} value={item.ratio ?? "--"} mono />
          <Fact label={t("factSize")} value={media?.size != null ? formatFileSize(media.size) : "--"} mono />
          <Fact label={t("factRuns")} value={String(item.runs)} mono />
          <Fact label={t("factVoice")} value={item.voice || "--"} />
          <Fact label={t("factStyle")} value={item.style || "--"} />
          <Fact label={t("factTopic")} value={item.topic || "--"} />
          <Fact label={t("factCreated")} value={item.created_at ? formatDateTime(new Date(item.created_at)) : "--"} mono />
          {item.state !== "done" ? <Fact label={t("factState")} value={item.state_label} /> : null}
        </dl>
        {item.locations.length ? (
          <p className="text-xs text-muted-foreground">{t("copiesReadable", { online: readable, copies: item.locations.length })}</p>
        ) : null}
        {item.can_reveal && (
          <Button size="sm" variant="secondary" className="w-fit" loading={reveal.isPending} onClick={() => reveal.mutate()}>
            {t("folder")}
          </Button>
        )}
        {reveal.isError && <p role="alert" className="text-sm text-danger">{mutationErrorText(reveal.error)}</p>}
      </section>

      <section aria-labelledby="lib-tags" className="flex flex-col gap-2">
        <h3 id="lib-tags" className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{t("tagsTitle")}</h3>
        <ul className="flex flex-wrap gap-1.5">
          {item.tags.map((tag) => (
            <li key={tag.label}>
              <span className="inline-flex items-center gap-1 rounded-sm border border-border px-2 py-0.5 text-xs text-secondary-foreground">
                {tag.label}
                {tag.origin === "meta" ? null : (
                  <button
                    type="button"
                    aria-label={t("removeTag", { tag: tag.label })}
                    className="rounded-xs text-muted-foreground hover:text-foreground"
                    onClick={() => patch.mutate({ add_tags: [], remove_tags: [tag.label] })}
                  >
                    <X className="size-3" aria-hidden />
                  </button>
                )}
              </span>
            </li>
          ))}
        </ul>
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            addTags();
          }}
        >
          <Input
            id="lib-add-tags"
            aria-label={t("addTags")}
            placeholder={t("addTagsPlaceholder")}
            size="sm"
            value={draft}
            onChange={(e) => {
              setDraft(e.target.value);
              setSaved(false);
            }}
          />
          <Button type="submit" size="sm" variant="secondary" disabled={!draft.trim()} loading={patch.isPending}>
            {t("saveTags")}
          </Button>
        </form>
        {saved ? <p className="text-xs text-success">{t("tagsSaved")}</p> : null}
      </section>

      <RunsSection title={t("usedIn")} empty={t("usedInEmpty")} runs={item.used_in} onNavigate={onNavigate} />
      <RunsSection title={t("parts")} empty={t("partsEmpty")} runs={item.exports} onNavigate={onNavigate} />

      {item.kind === "report" ? <Report id={item.id} /> : (
        <section aria-labelledby="lib-text" className="flex flex-col gap-2">
          <h3 id="lib-text" className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{t("text")}</h3>
          {item.body ? (
            <p className="max-h-64 overflow-y-auto whitespace-pre-wrap break-words rounded-md bg-surface p-3 text-sm leading-6 text-secondary-foreground">{item.body}</p>
          ) : (
            <p className="text-sm text-muted-foreground">{t("textEmpty")}</p>
          )}
        </section>
      )}

      {item.credits.length ? (
        <section aria-labelledby="lib-credits" className="flex flex-col gap-2">
          <h3 id="lib-credits" className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{t("credits")}</h3>
          <ul className="flex flex-col gap-1 text-sm text-secondary-foreground">
            {item.credits.map((credit) => <li key={credit}>{credit}</li>)}
          </ul>
        </section>
      ) : null}

      {item.error ? <p className="text-sm text-danger">{item.error}</p> : null}

      <div className="flex flex-wrap items-center gap-2 border-t border-border pt-4">
        {media ? (
          <a
            href={media.download}
            download={media.name}
            className={buttonVariants({ variant: "secondary", size: "md" })}
          >
            <Download className="size-4" aria-hidden />
            {t("downloadFile")}
          </a>
        ) : null}
        {item.state !== "processing" ? (
          <Button variant="secondary" icon={<RotateCcw className="size-4" aria-hidden />} loading={retry.isPending} onClick={() => retry.mutate()}>
            {item.state === "pending" ? t("prioritise") : t("retryAnalysis")}
          </Button>
        ) : null}
      </div>
    </div>
  );
}

function Fact({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className={mono ? "truncate font-mono tabular-nums text-foreground" : "truncate text-foreground"}>{value}</dd>
    </div>
  );
}

function RunsSection({ title, empty, runs, onNavigate }: { title: string; empty: string; runs: Run[]; onNavigate: (id: string) => void }) {
  const t = useT(messages);
  return (
    <section aria-label={title} className="flex flex-col gap-2">
      <h3 className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{title}</h3>
      {runs.length === 0 ? (
        <p className="text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {runs.map((run) => (
            <li key={run.run} className="flex flex-col gap-1 rounded-md border border-border p-3">
              <button type="button" onClick={() => onNavigate(run.output_id)} className="text-left text-sm font-medium text-foreground underline-offset-4 hover:underline">
                {run.output_title || run.run}
              </button>
              <ul className="flex flex-col gap-0.5 text-xs text-muted-foreground">
                {run.items.map((part, index) => (
                  <li key={`${part.asset_id}-${index}`}>
                    <button type="button" onClick={() => onNavigate(part.asset_id)} className="text-left underline-offset-4 hover:text-foreground hover:underline">
                      {part.scene ? `${part.scene}. ` : ""}{part.title}
                    </button>
                    {part.kind === "report" && <Report id={part.asset_id} />}
                  </li>
                ))}
              </ul>
              {run.flagged ? <p className="text-sm text-warning">{t("listenAgain", { numbers: run.flagged })}</p> : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Report({ id }: { id: string }) {
  const t = useT(messages);
  const [open, setOpen] = React.useState(false);
  const report = useLibraryReport(id, open);
  return (
    <div className="my-1 text-sm">
      <Button size="sm" variant="secondary" aria-expanded={open} onClick={() => setOpen(!open)}>
        {t("readReport")}
      </Button>
      {open && (report.isPending ? <Skeleton className="mt-2 h-16" /> : report.isError ? (
        <ErrorState
          title={t(report.error instanceof ApiError && report.error.status === 413 ? "reportLarge" : "reportFailed")}
          onRetry={() => void report.refetch()}
          retryLabel={t("retry")}
        />
      ) : (
        <p className="mt-2 max-h-64 overflow-y-auto whitespace-pre-wrap break-words text-secondary-foreground">{report.data.text}</p>
      ))}
    </div>
  );
}
