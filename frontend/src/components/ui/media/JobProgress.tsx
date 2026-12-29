"use client";

import * as React from "react";
import { StatusBadge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { formatDuration } from "./time";
import { StageList } from "./StageList";
import { cn } from "@/lib/utils/cn";
import type { Job } from "./types";
import { useT } from "@/i18n";
import { uiMessages } from "../messages";

const ACTIVE: Job["state"][] = ["queued", "running"];

/**
 * Seconds of work so far. While the job runs it ticks from `started_at` on this machine's clock;
 * otherwise it uses the engine's `elapsed`. Returns null when neither is known.
 */
export function elapsedSeconds(
  job: Pick<Job, "state" | "started_at" | "finished_at" | "elapsed">,
  nowSeconds: number | null,
): number | null {
  if (job.state === "running" && job.started_at != null) {
    return nowSeconds === null ? null : Math.max(0, nowSeconds - job.started_at);
  }
  if (job.elapsed != null) return job.elapsed;
  if (job.started_at != null && job.finished_at != null) return Math.max(0, job.finished_at - job.started_at);
  return null;
}

function noopSubscribe() {
  return () => undefined;
}

/**
 * Seconds since 1970, ticking once a second while active. Null on the server and before the first tick,
 * so the markup matches between server and client.
 */
function useNowSeconds(active: boolean): number | null {
  const mounted = React.useSyncExternalStore(noopSubscribe, () => true, () => false);
  const [now, setNow] = React.useState(0);
  React.useEffect(() => {
    if (!active) return;
    const id = setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => clearInterval(id);
  }, [active]);
  return mounted && now > 0 ? now : null;
}

export interface JobProgressProps {
  job: Job;
  variant?: "compact" | "full";
  className?: string;
}

/** A job: compact for a list row, full for a page. Progress is the engine's value only; never invented. */
export function JobProgress({ job, variant = "full", className }: JobProgressProps) {
  const t = useT(uiMessages);
  const active = job.state === "running";
  const now = useNowSeconds(active);
  const elapsed = elapsedSeconds(job, now);
  const isActive = ACTIVE.includes(job.state);
  const percent = job.progress != null ? Math.round(job.progress * 100) : null;

  if (variant === "compact") {
    return (
      <div className={cn("flex min-w-0 flex-col gap-1", className)}>
        <div className="flex min-w-0 items-center gap-2">
          <StatusBadge state={job.state === "interrupted" ? "failed" : job.state} label={job.state === "interrupted" ? t("stateInterrupted") : undefined} />
          <span className="min-w-0 truncate text-sm">{job.stage || job.title}</span>
          {elapsed != null ? <span className="ml-auto shrink-0 font-mono text-xs tabular-nums text-muted-foreground">{formatDuration(elapsed)}</span> : null}
        </div>
        {isActive ? <Progress value={job.progress ?? null} label={t("progressOf", { title: job.title })} stage={job.stage} /> : null}
      </div>
    );
  }

  return (
    <section className={cn("flex flex-col gap-4", className)} aria-label={job.title}>
      <header className="flex flex-wrap items-center gap-3">
        <h2 className="min-w-0 break-words text-lg font-semibold">{job.title}</h2>
        <StatusBadge state={job.state === "interrupted" ? "failed" : job.state} label={job.state === "interrupted" ? t("stateInterrupted") : undefined} />
        {elapsed != null ? (
          <span className="font-mono text-sm tabular-nums text-muted-foreground" aria-label={t("elapsedLabel")}>
            {formatDuration(elapsed)}
          </span>
        ) : null}
        {percent != null && isActive ? <span className="font-mono text-sm tabular-nums">{percent}%</span> : null}
      </header>
      {job.stage ? <p className="text-sm text-secondary-foreground">{job.stage}</p> : null}
      {isActive ? <Progress value={job.progress ?? null} label={t("progressOf", { title: job.title })} stage={job.stage} /> : null}
      {job.stages.length > 0 ? <StageList stages={job.stages} /> : null}
      {job.problem ? (
        <div role="alert" className="rounded-sm border border-danger/40 bg-danger-soft p-3 text-sm">
          <p className="text-danger">{job.problem.message}</p>
          {job.problem.hint ? <p className="mt-1 text-secondary-foreground">{job.problem.hint}</p> : null}
        </div>
      ) : null}
    </section>
  );
}
