"use client";

import * as React from "react";
import { Check, CircleDashed, Loader2, MinusCircle, X } from "lucide-react";
import { formatDuration } from "./time";
import { cn } from "@/lib/utils/cn";
import type { JobStage } from "./types";
import { useT } from "@/i18n";
import { uiMessages } from "../messages";

const STATE_TEXT: Record<JobStage["state"], keyof typeof uiMessages.vi> = {
  pending: "stagePending",
  running: "stateRunning",
  done: "stateDone",
  failed: "stateFailed",
  skipped: "stageSkipped",
};

/**
 * The steps of a job. A horizontal ruler on wide screens, a vertical list on narrow ones.
 * Percent is shown only when the engine measured it. `aria-live` announces stage changes only, never ticks.
 */
export function StageList({ stages, className, label }: { stages: JobStage[]; className?: string; label?: string }) {
  const t = useT(uiMessages);
  const runningIndex = stages.findIndex((s) => s.state === "running");
  const announcement = runningIndex >= 0 ? t("stageRunning", { label: stages[runningIndex]?.label ?? "" }) : "";
  const doneCount = stages.filter((s) => s.state === "done").length;

  return (
    <div className={cn("flex flex-col gap-2", className)}>
      <p className="sr-only" aria-live="polite">
        {announcement}
      </p>
      <ol aria-label={label ?? t("stages")} className="relative flex flex-col gap-3 md:flex-row md:gap-0">
        {stages.map((stage, index) => {
          const running = stage.state === "running";
          const failed = stage.state === "failed";
          const done = stage.state === "done";
          const Icon = done ? Check : failed ? X : stage.state === "skipped" ? MinusCircle : running ? Loader2 : CircleDashed;
          return (
            <li
              key={stage.key}
              aria-current={running ? "step" : undefined}
              className="relative flex min-w-0 flex-1 items-start gap-2 md:flex-col md:items-stretch md:gap-2 md:pr-3"
            >
              <div className="flex items-center gap-2 md:w-full">
                <span
                  className={cn(
                    "flex size-6 shrink-0 items-center justify-center rounded-full border",
                    done && "border-success text-success",
                    failed && "border-danger text-danger",
                    running && "border-accent text-accent",
                    !done && !failed && !running && "border-border text-muted-foreground",
                  )}
                  aria-hidden
                >
                  <Icon className={cn("size-3.5", running && "animate-spin motion-reduce:animate-none")} />
                </span>
                {/* Playhead: the running stage gets the accent cap on the ruler (wide screens only). */}
                <span
                  aria-hidden
                  className={cn("absolute left-0 top-0 hidden h-0.5 w-full md:block", running ? "bg-accent" : done ? "bg-success/60" : "bg-border")}
                />
              </div>
              <div className="flex min-w-0 flex-col">
                <span className={cn("line-clamp-2 text-sm leading-5", running ? "font-medium text-foreground" : "text-secondary-foreground")}>
                  {stage.label}
                </span>
                <span className="flex flex-wrap items-center gap-x-2 font-mono text-xs tabular-nums text-muted-foreground">
                  <span className="font-sans">{t(STATE_TEXT[stage.state])}</span>
                  {running && stage.progress != null ? <span>{Math.round(stage.progress * 100)}%</span> : null}
                  {stage.seconds != null ? <span>{formatDuration(stage.seconds)}</span> : null}
                </span>
              </div>
              <span className="sr-only">
                {t("stageOf", { index: index + 1, total: stages.length })}
              </span>
            </li>
          );
        })}
      </ol>
      <p className="text-xs text-muted-foreground">
        {t("stagesDone", { done: doneCount, total: stages.length })}
      </p>
    </div>
  );
}
