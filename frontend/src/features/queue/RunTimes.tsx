import { TimecodeText } from "@/components/ui/timecode";
import { useT } from "@/i18n";
import type { Job } from "@/types/job";
import { messages } from "./messages";

/** `withId` adds the run ID, which only the job detail needs: in a list it repeats what the title already says. */
export function RunTimes({ job, withId = false }: { job: Job; withId?: boolean }) {
  const t = useT(messages);
  if (job.engine !== "vietnamese") return null;
  const duration = job.outputs.find((file) => file.kind === "video")?.duration;
  const hasDuration = duration != null && Number.isFinite(duration) && duration > 0;
  const hasElapsed = job.elapsed != null && job.state !== "running";
  if (!withId && !hasDuration && !hasElapsed) return null;
  return (
    <div className="flex flex-wrap items-baseline gap-x-4 text-xs text-muted-foreground">
      {withId && <span className="break-all">{t("runId")} {job.id.replace(/^vietnamese:/, "")}</span>}
      {hasDuration && <span>{t("videoLength")} <TimecodeText seconds={duration} className="text-xs" /></span>}
      {hasElapsed && <span>{t("renderTime")} <TimecodeText seconds={job.elapsed ?? 0} className="text-xs" /></span>}
    </div>
  );
}
