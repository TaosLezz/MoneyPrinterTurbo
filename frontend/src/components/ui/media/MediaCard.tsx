"use client";

import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils/cn";
import { formatDuration } from "./time";
import { Thumbnail } from "./Thumbnail";
import type { MediaKind } from "./types";
import { useT } from "@/i18n";
import { uiMessages } from "../messages";

export const PREVIEW_DELAY_MS = 250;

export interface MediaCardProps {
  title: string;
  kind: MediaKind;
  poster?: string | null;
  /** URL of the video to preview on hover or focus. Not loaded until the delay passes. */
  previewSrc?: string | null;
  /** Seconds. Shown as mm:ss in the meta line. */
  duration?: number | null;
  /** Shown after the duration, for example "9:16". */
  aspectLabel?: string | null;
  state?: { label: string; tone?: "neutral" | "accent" | "success" | "warning" | "danger" };
  /** Quiet text in the meta line, for example "4 phút trước". */
  note?: string | null;
  /** Shows a checkbox that toggles selection. */
  selectable?: boolean;
  selected?: boolean;
  onSelectedChange?: (selected: boolean) => void;
  /** Action buttons. Each must be a real button. */
  actions?: React.ReactNode;
  /** Opens the item. Makes the title a link-like button. */
  onOpen?: () => void;
  openLabel?: string;
  selectLabel?: string;
  variant?: "card" | "row";
  priority?: boolean;
  className?: string;
}

/** Whether the device can hover. Touch devices get no hover preview. */
export function canHover(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
  return window.matchMedia("(hover: hover) and (pointer: fine)").matches;
}

/**
 * A film or file in a grid or list. The title keeps two lines so Vietnamese diacritics are not cut.
 * The preview video is only mounted after 250 ms of hover or focus, muted, and unmounted on leave.
 */
export function MediaCard({
  title,
  kind,
  poster,
  previewSrc,
  duration,
  aspectLabel,
  state,
  note,
  selectable = false,
  selected = false,
  onSelectedChange,
  actions,
  onOpen,
  openLabel,
  selectLabel,
  variant = "card",
  priority = false,
  className,
}: MediaCardProps) {
  const t = useT(uiMessages);
  const [previewing, setPreviewing] = React.useState(false);
  const timer = React.useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearTimer = React.useCallback(() => {
    if (timer.current !== null) {
      clearTimeout(timer.current);
      timer.current = null;
    }
  }, []);

  React.useEffect(() => clearTimer, [clearTimer]);

  const startPreview = () => {
    if (!previewSrc || kind !== "video" || !canHover()) return;
    clearTimer();
    timer.current = setTimeout(() => setPreviewing(true), PREVIEW_DELAY_MS);
  };
  const stopPreview = () => {
    clearTimer();
    setPreviewing(false);
  };

  const meta = [duration != null ? formatDuration(duration) : null, aspectLabel].filter(Boolean).join(" · ");

  const media = (
    <div className="relative" onMouseEnter={startPreview} onMouseLeave={stopPreview} onFocus={startPreview} onBlur={stopPreview}>
      {previewing && previewSrc ? (
        <video
          src={previewSrc}
          poster={poster ?? undefined}
          muted
          autoPlay
          loop
          playsInline
          preload="metadata"
          aria-hidden
          className="absolute inset-0 z-10 size-full rounded-sm bg-surface object-cover"
        />
      ) : null}
      <Thumbnail
        src={poster}
        kind={kind}
        alt={title}
        // Sound files have no picture: a wide, low box keeps them denser than videos.
        aspect={kind === "audio" ? 3 : 16 / 9}
        priority={priority}
        className={variant === "row" ? "w-28 shrink-0" : undefined}
      />
    </div>
  );

  const titleNode = onOpen ? (
    <button
      type="button"
      onClick={onOpen}
      // The whole card opens the item; actions and the checkbox stay above this area.
      className="line-clamp-2 min-w-0 break-words text-left text-sm font-medium leading-5 text-foreground underline-offset-4 outline-none after:absolute after:inset-0 after:z-10 after:rounded-md group-hover:underline focus-visible:after:ring-2 focus-visible:after:ring-ring max-sm:min-h-0"
      aria-label={`${openLabel ?? t("open")}: ${title}`}
    >
      {title}
    </button>
  ) : (
    <h3 className="line-clamp-2 break-words text-sm font-medium leading-5 text-foreground">{title}</h3>
  );

  return (
    <article
      data-selected={selected || undefined}
      className={cn(
        "group relative flex rounded-md",
        variant === "card" ? "flex-col gap-2.5" : "flex-row items-center gap-3 p-2",
        selected && "outline-2 outline-offset-4 outline-accent",
        className,
      )}
    >
      {selectable ? (
        <label className="absolute left-2 top-2 z-20 flex size-7 cursor-pointer items-center justify-center rounded-xs bg-background/80">
          <input
            type="checkbox"
            checked={selected}
            onChange={(e) => onSelectedChange?.(e.target.checked)}
            aria-label={`${selectLabel ?? t("select")}: ${title}`}
            className="size-4 accent-[var(--accent)]"
          />
        </label>
      ) : null}
      {media}
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        {titleNode}
        {meta || note || state?.label ? (
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {meta ? <span className="font-mono text-xs tabular-nums text-muted-foreground">{meta}</span> : null}
            {meta && note ? <span aria-hidden className="text-xs text-muted-foreground">·</span> : null}
            {note ? <span className="text-xs text-muted-foreground">{note}</span> : null}
            {state?.label ? <Badge tone={state.tone ?? "neutral"}>{state.label}</Badge> : null}
          </div>
        ) : null}
        {actions ? <div className="relative z-20 mt-1 flex flex-wrap items-center gap-1">{actions}</div> : null}
      </div>
    </article>
  );
}
