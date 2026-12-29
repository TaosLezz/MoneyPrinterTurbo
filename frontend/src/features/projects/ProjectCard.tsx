"use client";

import { Download, FolderOpen, Trash2 } from "lucide-react";

import { IconButton } from "@/components/ui/icon-button";
import { MediaCard } from "@/components/ui/media/MediaCard";
import { formatDateTime } from "@/lib/format";
import { useT } from "@/i18n";
import type { Job } from "@/types/job";
import { engineLabel } from "@/features/queue/logic";
import { messages } from "./messages";
import { primaryOutput, projectDuration, projectRatio, projectStateTone } from "./logic";

const STATE_LABEL = {
  running: "stateRunning",
  queued: "stateQueued",
  failed: "stateFailed",
  cancelled: "stateCancelled",
} as const;

const STATE_TONE = { running: "accent", queued: "neutral", failed: "danger", cancelled: "neutral" } as const;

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
  const when = job.finished_at ?? job.created_at;
  return (
    <article className="flex min-w-0 flex-col gap-2">
      <MediaCard
        title={job.title}
        kind={file?.kind ?? "video"}
        poster={file?.poster ?? null}
        previewSrc={file?.kind === "video" ? file.url : null}
        duration={projectDuration(job)}
        aspectLabel={projectRatio(job)}
        state={tone ? { label: t(STATE_LABEL[tone] as "stateRunning"), tone: STATE_TONE[tone] } : undefined}
        onOpen={onOpen}
        openLabel={t("open")}
        priority={priority}
        actions={
          <>
            <IconButton label={t("reveal")} tooltip={false} size="icon" variant="ghost" onClick={onReveal} className="size-8 max-sm:size-10">
              <FolderOpen className="size-4" aria-hidden />
            </IconButton>
            {file ? (
              <a
                href={file.download}
                download
                aria-label={`${t("download")}: ${job.title}`}
                className="inline-flex size-8 items-center justify-center max-sm:size-10 rounded-md text-muted-foreground hover:bg-hover hover:text-foreground"
              >
                <Download className="size-4" aria-hidden />
              </a>
            ) : null}
            <IconButton label={`${t("delete")}: ${job.title}`} tooltip={false} variant="ghost" onClick={onDelete} className="size-8 max-sm:size-10 hover:text-danger">
              <Trash2 className="size-4" aria-hidden />
            </IconButton>
          </>
        }
      />
      <p className="truncate text-xs text-muted-foreground">
        {engineLabel(job.engine)}
        {when ? ` · ${formatDateTime(when * 1000)}` : ""}
      </p>
    </article>
  );
}
