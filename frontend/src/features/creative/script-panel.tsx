"use client";

import Link from "next/link";

import { ErrorState, Skeleton } from "@/components/ui";
import { asApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { useRequest, type RequestDetail } from "./api";
import { messages } from "./messages";

type VideoRow = RequestDetail["videos"][number];

/**
 * The whole script of a topic request, read only: hooks and the words of every beat. Opened from a
 * link (`?script=<request>`), so a person can read what the voice will say before building the film.
 */
export function ScriptPanel({ id, onClose }: { id: string; onClose: () => void }) {
  const t = useT(messages);
  const request = useRequest(id);

  if (request.isPending) return <Skeleton className="h-40 w-full" />;
  if (request.isError) {
    return (
      <ErrorState
        title={t("scriptMissing")}
        cause={asApiError(request.error).message}
        retryLabel={t("retry")}
        onRetry={() => void request.refetch()}
      />
    );
  }
  const scripts = request.data.videos.filter((v) => v.script_text);
  return (
    <section aria-labelledby="creative-script" className="flex flex-col gap-6">
      <div className="flex items-baseline justify-between gap-4">
        <h2 id="creative-script" className="text-base font-medium">
          {t("scriptTitle")}: {request.data.topic}
        </h2>
        <button type="button" onClick={onClose} className="min-h-10 text-sm text-accent underline-offset-4 hover:underline">
          {t("scriptClose")}
        </button>
      </div>
      {scripts.length === 0 ? <p className="text-sm text-muted-foreground">{t("scriptEmpty")}</p> : null}
      {scripts.map((video) => (
        <ScriptBody key={video.n} video={video} />
      ))}
    </section>
  );
}

function ScriptBody({ video }: { video: VideoRow }) {
  const t = useT(messages);
  const text = video.script_text;
  if (!text) return null;
  return (
    <article className="flex flex-col gap-4 border-t border-border pt-5">
      <header className="flex flex-col gap-1">
        <span className="font-mono text-xs tabular-nums text-muted-foreground">{t("scriptVideo", { n: video.n })}</span>
        <h3 className="text-sm font-medium">{text.title}</h3>
      </header>
      <div className="flex flex-col gap-1">
        <span className="text-xs font-medium text-muted-foreground">{t("scriptHooks")}</span>
        <ol className="flex flex-col gap-1 text-sm">
          {text.hooks.map((hook, index) => (
            <li key={index} className={index === text.selected_hook ? "font-medium" : "text-muted-foreground"}>
              {index === text.selected_hook ? `${t("scriptChosen")}: ` : ""}
              {hook}
            </li>
          ))}
        </ol>
      </div>
      <ol className="flex flex-col divide-y divide-border">
        {text.beats.map((beat, index) => (
          <li key={beat.id} className="grid gap-1 py-3 sm:grid-cols-[8rem_1fr] sm:gap-4">
            <span className="font-mono text-xs tabular-nums text-muted-foreground">
              {String(index + 1).padStart(2, "0")} · {beat.purpose}
            </span>
            <p className="text-sm">{beat.narration || <span className="text-muted-foreground">{t("scriptSilent")}</span>}</p>
          </li>
        ))}
      </ol>
      {video.storyboard ? (
        <Link
          href={`/create/creative?tab=scenes&board=${encodeURIComponent(video.storyboard)}`}
          className="inline-flex min-h-10 w-fit items-center text-sm text-accent underline-offset-4 hover:underline"
        >
          {t("scriptEdit")}
        </Link>
      ) : null}
    </article>
  );
}
