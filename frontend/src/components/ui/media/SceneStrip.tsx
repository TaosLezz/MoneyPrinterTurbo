"use client";

import * as React from "react";
import { cn } from "@/lib/utils/cn";
import { formatDuration } from "./time";
import { useT } from "@/i18n";
import { uiMessages } from "../messages";

export interface Scene {
  id: string;
  label: string;
  /** Seconds. Blocks are sized in proportion to this. */
  duration: number;
}

/** Start time of each scene, in seconds from the beginning. */
export function sceneStarts(scenes: Scene[]): number[] {
  const starts: number[] = [];
  let t = 0;
  for (const s of scenes) {
    starts.push(t);
    t += Math.max(0, s.duration);
  }
  return starts;
}

/** Index of the scene that contains `time`. -1 when there are none. */
export function sceneIndexAt(scenes: Scene[], time: number): number {
  const starts = sceneStarts(scenes);
  let index = -1;
  for (let i = 0; i < starts.length; i += 1) {
    if (time >= (starts[i] ?? 0)) index = i;
  }
  return index;
}

export interface SceneStripProps {
  scenes: Scene[];
  /** Playhead position in seconds, or null when nothing plays. */
  currentTime?: number | null;
  onSeek?: (seconds: number) => void;
  label?: string;
  className?: string;
}

/**
 * Scenes as blocks sized by duration, horizontally scrollable so 60+ scenes stay usable.
 * Each block is a real button: click or Enter seeks; ← and → move between scenes.
 */
export function SceneStrip({ scenes, currentTime = null, onSeek, label, className }: SceneStripProps) {
  const t = useT(uiMessages);
  const starts = React.useMemo(() => sceneStarts(scenes), [scenes]);
  const total = scenes.reduce((sum, s) => sum + Math.max(0, s.duration), 0);
  const current = currentTime == null ? -1 : sceneIndexAt(scenes, currentTime);
  const refs = React.useRef<(HTMLButtonElement | null)[]>([]);

  const onKeyDown = (event: React.KeyboardEvent, index: number) => {
    const delta = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!delta) return;
    event.preventDefault();
    const next = Math.min(scenes.length - 1, Math.max(0, index + delta));
    refs.current[next]?.focus();
  };

  if (scenes.length === 0) return null;

  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <div role="list" aria-label={label ?? t("scenes")} className="flex min-w-0 gap-1 overflow-x-auto pb-2 pt-1">
        {scenes.map((scene, index) => {
          const isCurrent = index === current;
          const width = total > 0 ? (Math.max(0, scene.duration) / total) * 100 : 100 / scenes.length;
          return (
            <div role="listitem" key={scene.id} className="flex min-w-16 shrink-0 flex-col" style={{ flexBasis: `${Math.max(width, 2)}%`, minWidth: 64 }}>
              <button
                ref={(el) => {
                  refs.current[index] = el;
                }}
                type="button"
                aria-current={isCurrent ? "true" : undefined}
                aria-label={`${scene.label}, ${formatDuration(starts[index] ?? 0)}`}
                onClick={() => onSeek?.(starts[index] ?? 0)}
                onKeyDown={(e) => onKeyDown(e, index)}
                className={cn(
                  "relative flex h-14 flex-col justify-end overflow-hidden rounded-xs border bg-surface px-2 pb-1 text-left text-xs",
                  isCurrent ? "border-accent bg-accent-soft" : "border-border hover:border-border-strong",
                )}
              >
                <span className="truncate font-medium">{scene.label}</span>
                <span className="font-mono tabular-nums text-muted-foreground">{formatDuration(scene.duration)}</span>
                {isCurrent ? <span aria-hidden className="absolute inset-x-0 top-0 h-0.5 bg-accent" /> : null}
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}
