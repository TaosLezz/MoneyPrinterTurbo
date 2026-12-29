"use client";
import { Spinner } from "@/components/ui";
import { useT } from "@/i18n";
import { messages } from "./messages";
import type { JobRef } from "./api";

/** One background job: its state and the step the engine reports now. No invented percentage. */
export function JobLine({ job }: { job: JobRef | undefined }) {
  const t = useT(messages);
  if (!job) return null;
  const active = job.state === "running" || job.state === "queued";
  const failed = job.state === "failed" || job.state === "interrupted" || job.state === "cancelled";
  const label = active ? t("jobRunning") : job.state === "done" ? t("jobDone") : job.state === "interrupted" ? t("jobInterrupted") : t("jobFailed");
  return (
    <div role="status" aria-live="polite" className="flex items-start gap-3 text-sm">
      {active ? <Spinner className="mt-0.5 size-4" label={label} /> : null}
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className={failed ? "text-danger" : "text-secondary-foreground"}>{label}</span>
        {active && job.stage ? <span className="text-muted-foreground">{t("stageNow", { stage: job.stage })}</span> : null}
        {failed ? <span className="text-danger">{job.message || t("jobMessageDefault")}</span> : null}
      </div>
    </div>
  );
}
