"use client";

import * as React from "react";
import { cn } from "@/lib/utils/cn";
import { useT } from "@/i18n";
import { uiMessages } from "../messages";

export interface WaveformProps {
  /** Peaks 0–1. Null means "not available": the caller shows a progress line instead. */
  peaks: number[] | null;
  /** Playhead 0–1. */
  progress?: number;
  onSeek?: (fraction: number) => void;
  className?: string;
  label?: string;
}

/** Bars drawn as SVG from measured peaks. Never invents a shape when peaks are missing. */
export function Waveform({ peaks, progress = 0, onSeek, className, label }: WaveformProps) {
  const t = useT(uiMessages);
  const ref = React.useRef<SVGSVGElement>(null);
  const width = 1000;
  const height = 100;
  const bars = peaks ?? [];
  const barW = bars.length ? width / bars.length : 0;
  const playedX = Math.min(1, Math.max(0, progress)) * width;

  const seekFrom = (clientX: number) => {
    const rect = ref.current?.getBoundingClientRect();
    if (!rect || rect.width === 0) return;
    onSeek?.(Math.min(1, Math.max(0, (clientX - rect.left) / rect.width)));
  };

  return (
    <svg
      ref={ref}
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="none"
      role="img"
      aria-label={label ?? t("waveform")}
      className={cn("h-10 w-full touch-none", onSeek && "cursor-pointer", className)}
      onPointerDown={(e) => {
        if (!onSeek) return;
        seekFrom(e.clientX);
      }}
      onPointerMove={(e) => {
        if (onSeek && e.buttons === 1) seekFrom(e.clientX);
      }}
    >
      {bars.map((p, i) => {
        const h = Math.max(2, p * (height - 4));
        const x = i * barW;
        return (
          <rect
            key={i}
            x={x + barW * 0.2}
            y={(height - h) / 2}
            width={Math.max(0.5, barW * 0.6)}
            height={h}
            rx={barW * 0.3}
            className={x < playedX ? "fill-accent" : "fill-border-strong"}
          />
        );
      })}
      <rect x={playedX - 1} y={0} width={2} height={height} className="fill-accent" aria-hidden />
    </svg>
  );
}
