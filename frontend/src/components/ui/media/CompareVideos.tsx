"use client";

import * as React from "react";
import { Volume2, VolumeX, Pause, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils/cn";
import { formatDuration, clamp } from "./time";
import { MediaRange } from "./MediaRange";
import type { MediaRef } from "./types";
import { useT } from "@/i18n";
import { uiMessages } from "../messages";

export interface CompareItem {
  id: string;
  label: string;
  media: MediaRef;
  /** Facts for this film, shown under it. Any node. */
  facts?: React.ReactNode;
}

export interface CompareVideosProps {
  items: CompareItem[];
  className?: string;
  label?: string;
  /** Max drift in seconds before a film is nudged back into step. */
  driftTolerance?: number;
}

/**
 * 2 to 4 films side by side. Play, pause and seek act on all of them. Exactly one film is heard.
 */
export function CompareVideos({ items, className, label, driftTolerance = 0.15 }: CompareVideosProps) {
  const t = useT(uiMessages);
  const count = clamp(items.length, 0, 4);
  const shown = items.slice(0, count);
  const refs = React.useRef<(HTMLVideoElement | null)[]>([]);
  const [playing, setPlaying] = React.useState(false);
  const [time, setTime] = React.useState(0);
  const [duration, setDuration] = React.useState(0);
  const [heard, setHeard] = React.useState<string | null>(shown[0]?.id ?? null);
  const [error, setError] = React.useState<string | null>(null);

  if (shown.length < 2) {
    return <p className="text-sm text-muted-foreground">{t("compareMin")}</p>;
  }

  const all = () => refs.current.filter((v): v is HTMLVideoElement => v !== null);

  const playAll = async () => {
    setError(null);
    try {
      await Promise.all(all().map((v) => v.play()));
      setPlaying(true);
    } catch {
      setError(t("comparePlayFailed"));
    }
  };
  const pauseAll = () => {
    all().forEach((v) => v.pause());
    setPlaying(false);
  };
  const seekAll = (t: number) => {
    all().forEach((v) => {
      v.currentTime = t;
    });
    setTime(t);
  };

  const onLeaderTime = (index: number, el: HTMLVideoElement) => {
    if (index !== 0) return;
    setTime(el.currentTime);
    setDuration(Number.isFinite(el.duration) ? el.duration : 0);
    // Keep the others in step.
    all().forEach((v) => {
      if (v !== el && Math.abs(v.currentTime - el.currentTime) > driftTolerance) v.currentTime = el.currentTime;
    });
  };

  const applyHeard = (id: string) => {
    setHeard(id);
    shown.forEach((item, i) => {
      const v = refs.current[i];
      if (v) v.muted = item.id !== id;
    });
  };

  return (
    <section aria-label={label ?? t("compare")} className={cn("flex flex-col gap-3", className)}>
      <div className="grid gap-3" style={{ gridTemplateColumns: `repeat(${shown.length}, minmax(0, 1fr))` }}>
        {shown.map((item, i) => {
          const isHeard = heard === item.id;
          return (
            <figure key={item.id} className="flex min-w-0 flex-col gap-2">
              <div className={cn("overflow-hidden rounded-md border bg-black", isHeard ? "border-accent" : "border-border")}>
                <video
                  ref={(el) => {
                    refs.current[i] = el;
                  }}
                  src={item.media.url}
                  poster={item.media.poster ?? undefined}
                  preload="metadata"
                  playsInline
                  muted={!isHeard}
                  aria-label={item.label}
                  className="aspect-video w-full object-contain"
                  onTimeUpdate={(e) => onLeaderTime(i, e.currentTarget)}
                  onError={() => setError(t("compareOpenFailed", { name: item.label }))}
                />
              </div>
              <figcaption className="flex min-w-0 flex-col gap-1">
                <span className="truncate text-sm font-medium">{item.label}</span>
                {item.facts ? <div className="text-xs text-secondary-foreground">{item.facts}</div> : null}
              </figcaption>
              <Button
                variant={isHeard ? "primary" : "outline"}
                size="sm"
                icon={isHeard ? <Volume2 /> : <VolumeX />}
                aria-pressed={isHeard}
                onClick={() => applyHeard(item.id)}
              >
                {isHeard ? t("listening") : t("listenThis")}
              </Button>
            </figure>
          );
        })}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" size="sm" icon={playing ? <Pause /> : <Play />} onClick={() => (playing ? pauseAll() : void playAll())}>
          {playing ? t("pauseAll") : t("playAll")}
        </Button>
        <MediaRange
          value={time}
          max={duration || 0}
          step={0.05}
          label={t("sharedPosition")}
          valueText={t("timeOf", { time: formatDuration(time), duration: formatDuration(duration) })}
          onValueChange={seekAll}
          className="min-w-40 flex-1"
        />
        <span className="font-mono text-sm tabular-nums">
          {formatDuration(time)} / {formatDuration(duration)}
        </span>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
    </section>
  );
}
