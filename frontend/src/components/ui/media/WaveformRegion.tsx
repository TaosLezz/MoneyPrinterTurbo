"use client";

import * as React from "react";
import { Play, Square } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils/cn";
import { clamp, formatDuration } from "./time";
import { useT } from "@/i18n";
import { uiMessages } from "../messages";

export interface Region {
  /** Seconds from the start. */
  start: number;
  /** Seconds. */
  length: number;
}

export interface WaveformRegionProps {
  /** Peaks 0–1, or null when unavailable: then only the number fields are shown. */
  peaks: number[] | null;
  duration: number;
  value: Region;
  onChange: (region: Region) => void;
  minLength: number;
  maxLength: number;
  /** Plays the selected part of the audio, looped. Returns a stop function. Optional. */
  onPreview?: (region: Region) => () => void;
  className?: string;
  label?: string;
}

/** Keeps a region inside [0, duration] and within the length limits. */
export function normalizeRegion(region: Region, duration: number, minLength: number, maxLength: number): Region {
  const maxLen = Math.max(0, Math.min(maxLength, duration));
  const length = clamp(region.length, Math.min(minLength, maxLen), maxLen);
  const start = clamp(region.start, 0, Math.max(0, duration - length));
  return { start: Math.round(start * 10) / 10, length: Math.round(length * 10) / 10 };
}

const STEP = 0.1;
const BIG = 1;

/**
 * Picks a segment: start and length, on a waveform with two handles. Keyboard: ← → move 0.1 s (Shift 1 s);
 * the handles are sliders. Number fields give exact values. Loop preview when `onPreview` is set.
 */
export function WaveformRegion({ peaks, duration, value, onChange, minLength, maxLength, onPreview, className, label }: WaveformRegionProps) {
  const t = useT(uiMessages);
  const region = normalizeRegion(value, duration, minLength, maxLength);
  const end = region.start + region.length;
  const [previewing, setPreviewing] = React.useState(false);
  const stopRef = React.useRef<(() => void) | null>(null);
  const trackRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => () => stopRef.current?.(), []);

  const set = (next: Region) => onChange(normalizeRegion(next, duration, minLength, maxLength));

  const onHandleKey = (which: "start" | "end") => (e: React.KeyboardEvent) => {
    const step = e.shiftKey ? BIG : STEP;
    const dir = e.key === "ArrowRight" || e.key === "ArrowUp" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? -1 : 0;
    if (!dir) return;
    e.preventDefault();
    if (which === "start") {
      // Moving the start keeps the end fixed: length shrinks or grows.
      set({ start: region.start + dir * step, length: region.length - dir * step });
    } else {
      set({ start: region.start, length: region.length + dir * step });
    }
  };

  const onTrackPointer = (e: React.PointerEvent<HTMLDivElement>) => {
    const rect = trackRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || duration <= 0) return;
    const t = ((e.clientX - rect.left) / rect.width) * duration;
    // Click moves the nearer handle.
    const useStart = Math.abs(t - region.start) <= Math.abs(t - end);
    set(useStart ? { start: t, length: end - t } : { start: region.start, length: t - region.start });
  };

  const toggle = () => {
    if (!onPreview) return;
    if (previewing) {
      stopRef.current?.();
      stopRef.current = null;
      setPreviewing(false);
    } else {
      stopRef.current = onPreview(region);
      setPreviewing(true);
    }
  };

  const pct = (t: number) => (duration > 0 ? (t / duration) * 100 : 0);

  return (
    <div className={cn("flex flex-col gap-3", className)}>
      <div
        ref={trackRef}
        role="group"
        aria-label={label ?? t("pickRegion")}
        onPointerDown={onTrackPointer}
        className="relative h-16 cursor-pointer touch-none rounded-sm border border-border bg-surface px-1"
      >
        <div className="flex h-full items-center gap-px" aria-hidden>
          {(peaks ?? []).map((p, i) => {
            const t = ((i + 0.5) / (peaks?.length ?? 1)) * duration;
            const inside = t >= region.start && t <= end;
            return (
              <span
                key={i}
                className={cn("flex-1 rounded-xs", inside ? "bg-accent/70" : "bg-border-strong")}
                style={{ height: `${Math.max(6, p * 100)}%` }}
              />
            );
          })}
        </div>
        <div
          className="absolute inset-y-0 border-x-2 border-accent bg-accent-soft"
          style={{ left: `${pct(region.start)}%`, width: `${pct(region.length)}%` }}
          aria-hidden
        />
        <Handle
          label={t("regionStartHandle")}
          valueText={formatDuration(region.start)}
          left={pct(region.start)}
          onKeyDown={onHandleKey("start")}
        />
        <Handle label={t("regionEndHandle")} valueText={formatDuration(end)} left={pct(end)} onKeyDown={onHandleKey("end")} />
      </div>
      {peaks === null ? <p className="text-xs text-muted-foreground">{t("regionNoWave")}</p> : null}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Field id="region-start" label={t("regionStart")} hint={t("regionStartHint", { duration: formatDuration(duration) })}>
          {(p) => (
            <Input
              id={p.id}
              invalid={p.invalid}
              type="number"
              inputMode="decimal"
              min={0}
              max={duration}
              step={STEP}
              mono
              value={region.start}
              aria-describedby={p.describedBy}
              onChange={(e) => set({ start: Number(e.target.value), length: region.length })}
            />
          )}
        </Field>
        <Field id="region-length" label={t("regionLength")} hint={t("regionLengthHint", { min: minLength, max: maxLength })}>
          {(p) => (
            <Input
              id={p.id}
              invalid={p.invalid}
              type="number"
              inputMode="decimal"
              min={minLength}
              max={maxLength}
              step={STEP}
              mono
              value={region.length}
              aria-describedby={p.describedBy}
              onChange={(e) => set({ start: region.start, length: Number(e.target.value) })}
            />
          )}
        </Field>
        <div className="flex items-end">
          {onPreview ? (
            <Button variant="secondary" icon={previewing ? <Square /> : <Play />} onClick={toggle} aria-pressed={previewing}>
              {previewing ? t("stopPreview") : t("previewRegion")}
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function Handle({ label, valueText, left, onKeyDown }: { label: string; valueText: string; left: number; onKeyDown: (e: React.KeyboardEvent) => void }) {
  return (
    <span
      role="slider"
      tabIndex={0}
      aria-label={label}
      aria-valuetext={valueText}
      aria-valuemin={0}
      aria-valuenow={0}
      onKeyDown={onKeyDown}
      className="absolute inset-y-0 z-10 -ml-2 w-4 cursor-ew-resize rounded-xs focus-visible:outline-2"
      style={{ left: `${left}%` }}
    >
      <span className="absolute inset-y-1 left-1/2 w-0.5 -translate-x-1/2 rounded-full bg-accent" />
    </span>
  );
}
