"use client";

import { mutationErrorText } from "@/features/mutation-error";
import Link from "next/link";
import { Clapperboard, Square } from "lucide-react";

import { Button, InlineAlert, Progress } from "@/components/ui";
import { useT } from "@/i18n";
import { logicMessages } from "../messages.logic";
import {
  buildBlocker,
  buildStateLabel,
  isBuildActive,
  percentOf,
  projectIdOfFilm,
} from "../logic";
import { useBuildStatus, useFilm, useStartBuild, useStopBuild, type BoardDetail } from "./api";
import { Research } from "./research";
import { scenesMessages } from "./messages";

/** Stage names the engine writes into its log, as message keys. Unknown ones show as "stageUnknown". */
export const STAGE_KEYS: Record<string, "stageResearch" | "stageIdeas" | "stageScript" | "stageStoryboard" | "stageSound" | "stageShots" | "stageJoin" | "stageReview" | "stageDone"> = {
  research: "stageResearch",
  ideas: "stageIdeas",
  script: "stageScript",
  storyboard: "stageStoryboard",
  sound: "stageSound",
  shots: "stageShots",
  join: "stageJoin",
  review: "stageReview",
  done: "stageDone",
};

export function BuildPanel({
  detail,
  dirty,
  film,
  onStarted,
}: {
  detail: BoardDetail;
  dirty: boolean;
  film: string | null;
  onStarted: (film: string) => void;
}) {
  const t = useT(scenesMessages);
  const lt = useT(logicMessages);
  const status = useBuildStatus(film);
  const start = useStartBuild();
  const stop = useStopBuild();
  const state = status.data?.state ?? "idle";
  const building = isBuildActive(state);
  const blocker = buildBlocker({ problems: detail.problems.length, dirty, building }, lt);
  const percent = percentOf(status.data?.percent);
  const stage = status.data?.stage && STAGE_KEYS[status.data.stage] ? t(STAGE_KEYS[status.data.stage]) : t("stageUnknown");

  const startBuild = (draft: boolean) => {
    start.mutate({ token: detail.id, draft }, { onSuccess: (result) => onStarted(result.film) });
  };

  return (
    <div className="flex flex-col gap-3 border-t border-border pt-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" icon={<Clapperboard />} disabled={blocker !== null || start.isPending} loading={start.isPending} onClick={() => startBuild(true)} title={t("buildDraftHelp")}>
          {t("buildDraft")}
        </Button>
        <Button size="sm" variant="secondary" disabled={blocker !== null || start.isPending} onClick={() => startBuild(false)} title={t("buildFullHelp")}>
          {t("buildFull")}
        </Button>
        {building && film ? (
          <Button size="sm" variant="ghost" icon={<Square />} loading={stop.isPending} disabled={stop.isPending} onClick={() => stop.mutate(film)}>
            {stop.isPending ? t("stopping") : t("stop")}
          </Button>
        ) : null}
        <span className="text-xs text-muted-foreground">{blocker ?? t("buildDraftHelp")}</span>
      </div>
      {start.isError ? <InlineAlert tone="danger">{mutationErrorText(start.error)}</InlineAlert> : null}

      {film && status.data ? (
        <div className="flex flex-col gap-2" aria-live="polite">
          <Progress
            value={building ? percent : state === "finished" ? 100 : null}
            stage={building ? stage : buildStateLabel(state, lt)}
            label={t("progressLabel")}
          />
          {building && percent === null ? <p className="text-xs text-muted-foreground">{t("noPercent", { stage })}</p> : null}
          {status.data.last_line && building ? <p className="font-mono text-xs text-muted-foreground">{status.data.last_line}</p> : null}
          {state === "failed" || state === "interrupted" || state === "cancelled" ? (
            <InlineAlert tone={state === "cancelled" ? "info" : "danger"}>{buildStateLabel(state, lt)}. {t("buildFailed")}</InlineAlert>
          ) : null}
          {state === "finished" ? <BuildResult film={film} /> : null}
        </div>
      ) : null}
    </div>
  );
}

function BuildResult({ film }: { film: string }) {
  const t = useT(scenesMessages);
  const detail = useFilm(film);
  const url = detail.data?.video?.url ?? null;
  return (
    <div className="flex flex-col gap-3">
      <span className="text-sm font-medium">{t("result")}</span>
      {url ? <video src={url} controls preload="metadata" className="aspect-video w-full max-w-md rounded-lg bg-background" poster={detail.data?.video?.poster ?? undefined} /> : null}
      {detail.data && <Research facts={detail.data.facts} credits={detail.data.credits} />}
      <Link
        href={`/projects/${encodeURIComponent(projectIdOfFilm(film))}`}
        className="w-fit text-sm text-accent underline-offset-4 hover:underline"
      >
        {t("resultLink")}
      </Link>
    </div>
  );
}
