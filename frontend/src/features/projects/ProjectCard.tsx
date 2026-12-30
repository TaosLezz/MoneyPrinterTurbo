"use client";

import { MoreHorizontal } from "lucide-react";

import { Progress } from "@/components/ui/progress";
import { measuredPercent } from "@/features/queue/logic";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { MediaCard } from "@/components/ui/media/MediaCard";
import { formatDateTime } from "@/lib/format";
import { useT } from "@/i18n";
import type { Job } from "@/types/job";
import { messages } from "./messages";
import { primaryOutput, projectDuration, projectRatio, projectStateTone } from "./logic";

const STATE_LABEL = {
  running: "stateRunning",
  failed: "stateFailed",
} as const;

const STATE_TONE = { running: "accent", failed: "danger" } as const;

/** One project. The whole card opens it; the actions sit in one menu over the thumbnail. */
export function ProjectCard({
  job,
  onOpen,
  onReveal,
  onDelete,
  priority = false,
}: {
  job: Job;
  onOpen: () => void;
  onReveal: () => void;
  onDelete: () => void;
  priority?: boolean;
}) {
  const t = useT(messages);
  const file = primaryOutput(job);
  const tone = projectStateTone(job);
  const shown = tone === "running" || tone === "failed" ? tone : null;
  const when = job.finished_at ?? job.created_at;

  function download() {
    if (!file) return;
    const link = document.createElement("a");
    link.href = file.download;
    link.download = "";
    link.click();
  }

  return (
    <article className="group relative flex min-w-0 flex-col">
      <MediaCard
        title={job.title}
        kind={file?.kind ?? "video"}
        poster={file?.poster ?? null}
        previewSrc={file?.kind === "video" ? file.url : null}
        duration={projectDuration(job)}
        aspectLabel={projectRatio(job)}
        note={when ? formatDateTime(when * 1000) : null}
        state={shown ? { label: t(STATE_LABEL[shown] as "stateRunning"), tone: STATE_TONE[shown] } : undefined}
        actions={
          job.state === "running" ? (
            <div className="w-full">
              <Progress value={measuredPercent(job.progress)} stage={undefined} label={job.stage || t("stateRunning")} />
            </div>
          ) : undefined
        }
        onOpen={onOpen}
        openLabel={t("open")}
        priority={priority}
      />
      <div className="absolute right-2 top-2 z-30 max-sm:opacity-100 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 has-[[data-state=open]]:opacity-100">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              aria-label={`${t("moreActions")}: ${job.title}`}
              className="inline-flex size-10 items-center justify-center rounded-md bg-background/85 text-foreground shadow-sm hover:bg-elevated sm:size-8"
            >
              <MoreHorizontal className="size-4" aria-hidden />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent>
            <DropdownMenuItem onSelect={onReveal}>{t("reveal")}</DropdownMenuItem>
            {file ? <DropdownMenuItem onSelect={download}>{t("download")}</DropdownMenuItem> : null}
            {job.can_delete ? <DropdownMenuItem destructive onSelect={onDelete}>{t("delete")}</DropdownMenuItem> : null}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </article>
  );
}
