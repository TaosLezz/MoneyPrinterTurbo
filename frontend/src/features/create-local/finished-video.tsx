import { useState } from "react";
import { formatTimecode } from "@/components/ui/timecode";
import { useT } from "@/i18n";
import type { MediaRef } from "@/lib/api/schema";
import { messages } from "./messages";

export function FinishedVideo({ video, runId, label }: { video: MediaRef; runId: string; label?: string }) {
  const t = useT(messages);
  const [metadata, setMetadata] = useState<{ url: string; duration: number }>();
  const seconds = metadata?.url === video.url ? metadata.duration : video.duration;
  return (
    <span className="block">
      <video controls preload={video.duration == null ? "metadata" : "none"} src={video.url} aria-label={label ?? video.name}
        className="mx-auto block max-h-[70vh] w-full rounded-md"
        onLoadedMetadata={({ currentTarget }) => setMetadata({ url: video.url, duration: currentTarget.duration })} />
      <span className="block break-all py-2 text-xs text-muted-foreground">
        {t("runLabel")} · {runId}
        {seconds != null && Number.isFinite(seconds) && <span className="font-mono tabular-nums"> · {formatTimecode(seconds)}</span>}
      </span>
    </span>
  );
}
