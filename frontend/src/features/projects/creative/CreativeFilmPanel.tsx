"use client";

import { mutationErrorText } from "@/features/mutation-error";
import Link from "next/link";
import { useState } from "react";
import { Clapperboard, Square } from "lucide-react";

import { Research } from "@/features/creative/scenes/research";
import { Button, Disclosure, ErrorState, Skeleton } from "@/components/ui";
import { asApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { useBuildStatus, useFilm, useStartBuild, useStopBuild, type FilmDetail } from "@/features/creative/scenes/api";
import { isBuildActive } from "@/features/creative/logic";
import type { EnginePanelProps } from "@/features/projects/engine-panels";
import { clock, canRebuild, filmNameOf, moodKey, rulerPercent, scoreText, sortFindings } from "./logic";
import { messages } from "./messages";

type Shot = FilmDetail["shots"][number];
type Finding = FilmDetail["findings"][number];

/**
 * The film page of the Creative Engine: shots with their real stills and narration, the cast, the
 * music and credits, the quality report with findings on a ruler, and the build again. Everything shown
 * is what the engine wrote; a missing review is said plainly, never a pass.
 *
 * `seek` moves the page's player (the project page passes it). Without it the times are shown as text.
 */
export function CreativeFilmPanel({ job, seek }: EnginePanelProps & { seek?: (seconds: number) => void }) {
  const t = useT(messages);
  const name = filmNameOf(job.id);
  const film = useFilm(name);

  if (film.isPending) return <Skeleton className="h-64 w-full" />;
  if (film.isError) {
    return (
      <ErrorState
        title={t("loadFailed")}
        cause={asApiError(film.error).message || t("loadCause")}
        retryLabel={t("retry")}
        onRetry={() => void film.refetch()}
      />
    );
  }
  const detail = film.data;
  const video = job.outputs.find((file) => file.kind === "video");
  const ratio = video?.width && video?.height ? `${video.width} / ${video.height}` : "9 / 16";

  return (
    <section aria-labelledby="film-panel-title" className="flex flex-col gap-10">
      <h2 id="film-panel-title" className="sr-only">{t("filmTitle")}</h2>
      <Storyboard detail={detail} ratio={ratio} seek={seek} />
      <Cast detail={detail} />
      <Music detail={detail} />
      <FilmResearch facts={detail.facts} credits={detail.credits} />
      <Quality detail={detail} seek={seek} />
      <Rebuild name={name} detail={detail} />
    </section>
  );
}

function Storyboard({ detail, ratio, seek }: { detail: FilmDetail; ratio: string; seek?: (seconds: number) => void }) {
  const t = useT(messages);
  const voice = detail.sound.voice;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h3 className="text-sm font-medium">{t("storyboard")}</h3>
        <p className="font-mono text-xs tabular-nums text-muted-foreground">
          {t("summary", { seconds: Math.round(detail.seconds ?? 0), shots: detail.shots.length })}
          {" · "}
          {voice ? `${t("voice")}: ${voice}` : t("voiceNone")}
        </p>
      </div>
      {detail.shots.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("noShots")}</p>
      ) : (
        <ol className="flex flex-col divide-y divide-border">
          {detail.shots.map((shot) => (
            <ShotRow key={shot.id} shot={shot} ratio={ratio} seek={seek} />
          ))}
        </ol>
      )}
      {voice ? <p className="text-xs text-muted-foreground">{t("voiceAll")}</p> : null}
    </div>
  );
}

function ShotRow({ shot, ratio, seek }: { shot: Shot; ratio: string; seek?: (seconds: number) => void }) {
  const t = useT(messages);
  const end = shot.start + shot.seconds;
  const jump = () => seek?.(shot.start);
  return (
    <li className="grid grid-cols-[minmax(0,5.5rem)_minmax(0,1fr)] gap-4 py-4 sm:grid-cols-[7rem_minmax(0,1fr)] sm:gap-5">
      <button
        type="button"
        onClick={jump}
        disabled={!seek}
        aria-label={t("jump", { time: clock(shot.start) })}
        className="group flex flex-col gap-1.5 text-left disabled:cursor-default"
      >
        <span className="relative block w-full overflow-hidden rounded-sm bg-surface" style={{ aspectRatio: ratio }}>
          {shot.still_url ? (
            // eslint-disable-next-line @next/next/no-img-element -- a real still from the film, served by the API
            <img src={shot.still_url} alt="" loading="lazy" className="size-full object-cover" />
          ) : null}
        </span>
        <span className="font-mono text-xs tabular-nums text-muted-foreground">
          {clock(shot.start)}–{clock(end)}
        </span>
      </button>
      <div className="flex min-w-0 flex-col gap-1.5">
        <p className="text-sm font-medium">{shot.visual}</p>
        <p className="text-sm text-muted-foreground">{shot.narration || t("silent")}</p>
      </div>
    </li>
  );
}

function Cast({ detail }: { detail: FilmDetail }) {
  const t = useT(messages);
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-sm font-medium">{t("characters")}</h3>
      {detail.characters.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("charactersNone")}</p>
      ) : (
        <ul className="flex flex-col divide-y divide-border">
          {detail.characters.map((character) => (
            <li key={character.name} className="flex items-baseline justify-between gap-4 py-2.5 text-sm">
              <span className="min-w-0">
                <span className="font-medium">{character.name}</span>
                {character.role ? <span className="text-muted-foreground"> · {character.role}</span> : null}
              </span>
              <span className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">
                {t("charactersIn", { n: character.shots.length })}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Music({ detail }: { detail: FilmDetail }) {
  const t = useT(messages);
  const moodMessage = moodKey(detail.sound.music);
  const mood = moodMessage ? t(moodMessage) : "";
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-sm font-medium">{t("music")}</h3>
      <p className="text-sm">{mood ? `${t("musicMood")}: ${mood}` : t("noMusic")}</p>
    </div>
  );
}

function Quality({ detail, seek }: { detail: FilmDetail; seek?: (seconds: number) => void }) {
  const t = useT(messages);
  const findings = sortFindings(detail.findings);
  const total = detail.seconds ?? null;
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <h3 className="text-sm font-medium">{t("quality")}</h3>
        {detail.review_message ? <p className="text-sm text-muted-foreground">{detail.review_message}</p> : null}
        {detail.total != null ? (
          <p className="text-sm font-mono tabular-nums">
            {t("internalScore", { total: String(detail.total), verdict: detail.passed ? t("verdictPassed") : t("verdictNotYet") })}
          </p>
        ) : null}
      </div>

      {detail.scores.length > 0 ? (
        <div className="flex flex-col gap-2">
          <span className="text-xs font-medium text-muted-foreground">{t("scores")}</span>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[32rem] text-sm">
              <thead>
                <tr className="text-left text-xs text-muted-foreground">
                  <th className="py-2 pr-4 font-medium">{t("criterion")}</th>
                  <th className="py-2 pr-4 text-right font-medium">{t("scoreHeader")}</th>
                  <th className="py-2 font-medium">{t("evidence")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {detail.scores.map((score) => (
                  <tr key={score.name} className="align-top">
                    <td className="py-2 pr-4">{t(`crit_${score.name}` as "crit_hook")}</td>
                    <td className="py-2 pr-4 text-right font-mono tabular-nums">{scoreText(score.points, score.max_points)}</td>
                    <td className="py-2 text-muted-foreground">{score.evidence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      <div className="flex flex-col gap-3">
        <span className="text-xs font-medium text-muted-foreground">{t("timeline")}</span>
        <Ruler findings={findings} total={total} seek={seek} />
      </div>

      <div className="flex flex-col gap-2">
        <span className="text-xs font-medium text-muted-foreground">{t("findings")}</span>
        {findings.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("findingsNone")}</p>
        ) : (
          <ul className="flex flex-col divide-y divide-border">
            {findings.map((finding) => (
              <FindingRow key={`${finding.check}-${finding.start}`} finding={finding} seek={seek} />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/** A thin ruler with one tick per finding. The ruler is the playhead's own grammar: no bar, no fill. */
function Ruler({ findings, total, seek }: { findings: Finding[]; total: number | null | undefined; seek?: (seconds: number) => void }) {
  const t = useT(messages);
  if (!total) return <p className="text-sm text-muted-foreground">{t("noShots")}</p>;
  return (
    <div className="relative h-8 w-full">
      <div className="absolute inset-x-0 top-4 h-px bg-border" aria-hidden />
      {findings.map((finding) => {
        const left = rulerPercent(finding.start, total) ?? 0;
        const width = Math.max(0.6, ((finding.end - finding.start) / total) * 100);
        return (
          <button
            key={`${finding.check}-${finding.start}`}
            type="button"
            onClick={() => seek?.(finding.start)}
            disabled={!seek}
            aria-label={`${clock(finding.start)} · ${finding.check}`}
            className="absolute top-2 h-4 -translate-x-px rounded-sm bg-warning/80 hover:bg-warning disabled:cursor-default"
            style={{ left: `${left}%`, width: `${width}%`, minWidth: "4px" }}
          />
        );
      })}
    </div>
  );
}

function FindingRow({ finding, seek }: { finding: Finding; seek?: (seconds: number) => void }) {
  const t = useT(messages);
  const severity = finding.severity === "major" ? t("severityMajor") : finding.severity === "minor" ? t("severityMinor") : t("severityInfo");
  return (
    <li className="grid gap-1 py-3 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-4">
      <button
        type="button"
        onClick={() => seek?.(finding.start)}
        disabled={!seek}
        className="flex flex-col text-left font-mono text-xs tabular-nums text-muted-foreground disabled:cursor-default"
      >
        <span>{clock(finding.start)}–{clock(finding.end)}</span>
        <span>{severity}</span>
      </button>
      <div className="flex min-w-0 flex-col gap-1 text-sm">
        <span className="font-medium">{finding.check}</span>
        <span className="text-muted-foreground">{finding.evidence}</span>
        {finding.fix ? <span>{finding.fix}</span> : null}
      </div>
    </li>
  );
}

function Rebuild({ name, detail }: { name: string; detail: FilmDetail }) {
  const t = useT(messages);
  const status = useBuildStatus(name);
  const start = useStartBuild();
  const stop = useStopBuild();
  const [problem, setProblem] = useState<string | null>(null);
  const running = isBuildActive(status.data?.state ?? "");
  const token = detail.board_token ?? null;

  const build = (draft: boolean) => {
    if (!token) return;
    setProblem(null);
    start.mutate({ token, draft }, { onError: (error) => setProblem(mutationErrorText(error)) });
  };

  return (
    <div className="flex flex-col gap-4 border-t border-border pt-6">
      <div className="flex flex-wrap items-center gap-3">
        {canRebuild(token) ? (
          <Link
            href={`/create/creative?tab=scenes&board=${encodeURIComponent(token ?? "")}&film=${encodeURIComponent(name)}`}
            className="inline-flex min-h-10 items-center text-sm text-accent underline-offset-4 hover:underline"
          >
            {t("editScenes")}
          </Link>
        ) : (
          <span className="text-sm text-muted-foreground">{t("editNoBoard")}</span>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" size="sm" icon={<Clapperboard />} disabled={!canRebuild(token) || running} loading={start.isPending} onClick={() => build(true)}>
          {t("rebuildDraft")}
        </Button>
        <Button variant="outline" size="sm" disabled={!canRebuild(token) || running} onClick={() => build(false)}>
          {t("rebuildFull")}
        </Button>
        {running ? (
          <Button variant="ghost" size="sm" icon={<Square />} loading={stop.isPending} onClick={() => stop.mutate(name)}>
            {t("rebuildStop")}
          </Button>
        ) : null}
        {running ? (
          <p role="status" aria-live="polite" className="font-mono text-xs tabular-nums text-muted-foreground">
            {t("rebuildRunning")}
            {status.data?.percent != null ? ` · ${Math.round(status.data.percent * 100)}%` : ""}
            {status.data?.stage ? ` · ${status.data.stage}` : ""}
          </p>
        ) : null}
        {!running && status.data?.state === "finished" ? <p className="text-sm text-success">{t("rebuildDone")}</p> : null}
        {!running && (status.data?.state === "failed" || status.data?.state === "interrupted") ? (
          <p className="text-sm text-danger">{t("rebuildFailed")}</p>
        ) : null}
        {problem ? <p className="text-sm text-danger">{problem}</p> : null}
      </div>
    </div>
  );
}

export function FilmResearch({ facts, credits }: Pick<FilmDetail, "facts" | "credits">) {
  const t = useT(messages);
  if (!facts.length && !credits.length) return null;
  return (
    <Disclosure title={t(facts.length ? "research" : "credits")}>
      <Research facts={facts} credits={credits} />
    </Disclosure>
  );
}
