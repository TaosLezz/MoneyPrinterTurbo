import * as React from "react";

import { cn } from "@/lib/utils/cn";

export type MediaRangeProps = {
  value: number;
  max: number;
  step: number;
  /** Accessible name: position, volume. */
  label: string;
  valueText?: string;
  onValueChange: (value: number) => void;
  className?: string;
};

/** Seek bar and volume bar of the players: a thin line that fills up, with a round handle. */
export function MediaRange({ value, max, step, label, valueText, onValueChange, className }: MediaRangeProps) {
  const filled = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0;
  return (
    <input
      type="range"
      min={0}
      max={max}
      step={step}
      value={value}
      aria-label={label}
      aria-valuetext={valueText}
      onChange={(event) => onValueChange(Number(event.target.value))}
      className={cn("media-range", className)}
      style={{ "--filled": `${filled}%` } as React.CSSProperties}
    />
  );
}
