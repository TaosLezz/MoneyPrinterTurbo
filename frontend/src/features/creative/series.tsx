"use client";

import { useState } from "react";

import { Button, ErrorState, Field, InlineAlert, Input, Select, Skeleton } from "@/components/ui";
import { asApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { isActiveState } from "./logic";
import { useSeries, useSeriesList, useStartSeries, type SeriesEpisode } from "./api";
import { messages } from "./messages";

const STAGE_KEYS = {
  waiting: "stageWaiting",
  write: "stageWrite",
  voice: "stageVoice",
  build: "stageBuild",
  done: "stageDone",
  failed: "stageFailed",
} as const;

/** Five episodes of one topic, made on this machine: pick a series, see each episode, play or download it. */
export function SeriesSection() {
  const t = useT(messages);
  const list = useSeriesList();
  const start = useStartSeries();
  const [topic, setTopic] = useState("");
  const [chosen, setChosen] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const selected = chosen ?? list.data?.[0]?.id ?? null;
  const detail = useSeries(selected);
  const activeNow = (list.data ?? []).some((s) => isActiveState(s.state));

  const submit = () => {
    const text = topic.trim();
    if (!text) return;
    setProblem(null);
    start.mutate(text, {
      onSuccess: (made) => {
        setChosen(made.id);
        setTopic("");
      },
      onError: (error) => setProblem(asApiError(error).message || t("seriesStartFailed")),
    });
  };

  return (
    <section aria-labelledby="creative-series" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h2 id="creative-series" className="text-sm font-medium">{t("seriesTitle")}</h2>
        <p className="text-sm text-muted-foreground">{t("seriesHelp")}</p>
      </div>
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
        className="flex flex-col gap-2 sm:flex-row sm:items-end"
      >
        <Field id="series-topic" label={t("seriesTopic")} className="sm:flex-1">
          <Input
            id="series-topic"
            value={topic}
            maxLength={100}
            placeholder={t("seriesTopicPlaceholder")}
            onChange={(event) => setTopic(event.target.value)}
            disabled={start.isPending || activeNow}
          />
        </Field>
        <Button type="submit" variant="secondary" loading={start.isPending} disabled={!topic.trim() || start.isPending || activeNow}>
          {t("seriesStart")}
        </Button>
      </form>
      {problem ? <InlineAlert tone="danger">{problem}</InlineAlert> : null}

      {list.isPending ? <Skeleton className="h-12 w-full" /> : null}
      {list.isError ? <ErrorState title={t("seriesTitle")} onRetry={() => list.refetch()} /> : null}
      {list.data && list.data.length === 0 ? <p className="text-sm text-muted-foreground">{t("seriesEmpty")}</p> : null}
      {list.data && list.data.length > 0 ? (
        <div className="flex flex-col gap-4">
          <Field id="series-pick" label={t("seriesPick")}>
            <Select
              id="series-pick"
              value={selected ?? ""}
              onValueChange={(value) => setChosen(value)}
              options={list.data.map((s) => ({ value: s.id, label: `${s.created_at} · ${s.topic}` }))}
            />
          </Field>
          {detail.isPending && selected ? <Skeleton className="h-40 w-full" /> : null}
          {detail.isError ? <ErrorState title={t("seriesTitle")} onRetry={() => detail.refetch()} /> : null}
          {detail.data ? (
            <div className="flex flex-col gap-4">
              <p className="text-sm text-muted-foreground">
                <span>{t(`seriesState_${detail.data.state}` as "seriesState_running")}</span>
                <span className="font-mono tabular-nums"> · {t("seriesCount", { done: detail.data.done })}</span>
              </p>
              <ol className="grid gap-6 sm:grid-cols-2 xl:grid-cols-3">
                {detail.data.episodes.map((episode) => (
                  <EpisodeCard key={episode.n} episode={episode} />
                ))}
              </ol>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

function EpisodeCard({ episode }: { episode: SeriesEpisode }) {
  const t = useT(messages);
  const film = episode.film as { url?: string; download?: string } | null;
  const title = episode.title || t("episodeTitle", { n: episode.n });
  return (
    <li className="flex min-w-0 flex-col gap-2">
      <h3 className="text-sm font-medium">{title}</h3>
      {film?.url ? (
        <>
          <video controls preload="metadata" src={film.url} aria-label={title} className="w-full rounded-md bg-black" />
          {film.download ? (
            <a href={film.download} download className="w-fit text-sm text-accent underline-offset-4 hover:underline">
              {t("episodeDownload", { n: episode.n })}
            </a>
          ) : null}
        </>
      ) : (
        <p className="text-sm text-muted-foreground">{t(STAGE_KEYS[episode.stage as keyof typeof STAGE_KEYS] ?? "stageWaiting")}</p>
      )}
      {episode.voice ? <p className="text-xs text-muted-foreground">{t("episodeVoice", { voice: episode.voice })}</p> : null}
    </li>
  );
}
