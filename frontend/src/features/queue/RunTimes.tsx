import { TimecodeText } from "@/components/ui/timecode";
import { useT } from "@/i18n";
import type { Job } from "@/types/job";
import { messages } from "./messages";

export function RunTimes({ job }: { job: Job }) {
  const t = useT(messages);
  if (job.engine !== "vietnamese") return null;
  const duration = job.outputs.find((file) => file.kind === "video")?.duration;
  return (
    <div className="flex flex-wrap gap-x-4 text-xs text-muted-foreground">
      <span className="break-all">{t("runId")} {job.id.replace(/^vietnamese:/, "")}</span>
      {duration != null && Number.isFinite(duration) && duration > 0 && (
        <span>{t("videoLength")} <TimecodeText seconds={duration} /></span>
      )}
      {job.elapsed != null && job.state !== "running" && (
        <span>{t("renderTime")} <TimecodeText seconds={job.elapsed} /></span>
      )}
    </div>
  );
}
