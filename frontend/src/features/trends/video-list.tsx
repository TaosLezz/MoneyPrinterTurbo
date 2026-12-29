"use client";
import { Badge } from "@/components/ui";
import { useT } from "@/i18n";
import { messages } from "./messages";
import { formatDateVi, formatViews } from "./logic";
import type { VideoRow } from "./api";

/** The found videos. The state is shown as text; only "saved" carries a colour, as it differs from the rest. */
export function VideoList({ videos, selected, onSelect }: { videos: VideoRow[]; selected: string | null; onSelect: (id: string) => void }) {
  const t = useT(messages);
  const stateLabel: Record<string, string> = {
    discovered: t("stateDiscovered"),
    separated: t("stateSeparated"),
    evaluated: t("stateEvaluated"),
    saved: t("stateSaved"),
  };
  return (
    <ul aria-label={t("listTitle")} className="flex flex-col divide-y divide-border rounded-md border border-border">
      {videos.map((video) => {
        const isSelected = video.id === selected;
        return (
          <li key={video.id}>
            <button
              type="button"
              aria-current={isSelected ? "true" : undefined}
              aria-label={`${t("selectLabel")}: ${video.title}`}
              onClick={() => onSelect(video.id)}
              className={`relative flex w-full min-w-0 flex-col gap-1 px-4 py-3 text-left transition-colors hover:bg-elevated focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${isSelected ? "bg-elevated" : ""}`}
            >
              {/* The playhead: a thin accent line marks the selected video. */}
              {isSelected ? <span aria-hidden className="absolute inset-y-0 left-0 w-0.5 bg-accent" /> : null}
              <span className="line-clamp-2 text-sm font-medium text-foreground">{video.title}</span>
              <span className="truncate text-xs text-muted-foreground">
                {video.channel} · {t("views", { count: formatViews(video.view_count) })} · {formatDateVi(video.upload_date)}
              </span>
              <span className="mt-0.5 flex items-center gap-2 text-xs">
                {video.state === "saved" ? <Badge tone="success">{stateLabel[video.state]}</Badge> : <span className="text-secondary-foreground">{stateLabel[video.state] ?? video.state_label}</span>}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
