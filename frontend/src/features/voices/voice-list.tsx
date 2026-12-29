"use client";
import * as React from "react";
import { Play, Pause, Star, Loader2, Check } from "lucide-react";
import { AudioPlayer, type MediaRef } from "@/components/ui/media";
import { Badge, Button } from "@/components/ui";
import { cn } from "@/lib/utils/cn";
import type { VoiceOut } from "./api";
import { displayName, shortLine } from "./names";
import { orderForList } from "./facets";

export type VoiceListProps = {
  items: VoiceOut[];
  activeId: string | null;
  onActiveChange: (id: string) => void;
  /** Voice whose preview is playing or being made. */
  playingId?: string | null;
  /** Preview state of the playing voice. */
  previewState?: "idle" | "making" | "ready" | "failed";
  previewMedia?: MediaRef | null;
  previewError?: string;
  onPlay?: (voice: VoiceOut) => void;
  onToggleFavourite?: (voice: VoiceOut) => void;
  /** Enter: choose (picker) or select (page). */
  onChoose?: (voice: VoiceOut) => void;
  /** Key C: add to the comparison tray. */
  onCompare?: (voice: VoiceOut) => void;
  chosenId?: string | null;
  /** Labels the listbox. */
  labelledBy?: string;
  compact?: boolean;
  /** Show the row's choose button (picker). */
  showChoose?: boolean;
};

/** Row states: only what is NOT ready is shown, with the reason. */
export function stateNote(v: VoiceOut): string | null {
  if (v.state === "ready") return null;
  const why = v.reason || "Chưa dùng được";
  return why;
}

/**
 * Dense, keyboard-first rows. ↑/↓ move, Home/End jump, Space plays the preview, F favourite,
 * C adds to comparison, Enter chooses. Unavailable voices stay visible, after the ready ones.
 */
export function VoiceList({
  items, activeId, onActiveChange, playingId = null, previewState = "idle", previewMedia = null, previewError, onPlay,
  onToggleFavourite, onChoose, onCompare, chosenId, labelledBy, compact = false, showChoose = false,
}: VoiceListProps) {
  const { ready, other } = orderForList(items);
  const ordered = [...ready, ...other];
  const listId = React.useId();
  const activeIndex = ordered.findIndex((v) => v.id === activeId);
  const activeVoice = activeIndex >= 0 ? ordered[activeIndex] : undefined;

  const select = (i: number) => {
    const v = ordered[Math.min(ordered.length - 1, Math.max(0, i))];
    if (v) onActiveChange(v.id);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowDown") { e.preventDefault(); select(activeIndex < 0 ? 0 : activeIndex + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); select(activeIndex < 0 ? 0 : activeIndex - 1); }
    else if (e.key === "Home") { e.preventDefault(); select(0); }
    else if (e.key === "End") { e.preventDefault(); select(ordered.length - 1); }
    else if (e.key === " " && activeVoice) { e.preventDefault(); onPlay?.(activeVoice); }
    else if ((e.key === "f" || e.key === "F") && activeVoice) { onToggleFavourite?.(activeVoice); }
    else if ((e.key === "c" || e.key === "C") && activeVoice) { onCompare?.(activeVoice); }
    else if (e.key === "Enter" && activeVoice && activeVoice.state === "ready") { e.preventDefault(); onChoose?.(activeVoice); }
  };

  const renderRow = (v: VoiceOut, index: number) => {
    const isActive = v.id === activeId;
    const isPlaying = v.id === playingId;
    const available = v.state === "ready";
    const note = stateNote(v);
    return (
      <div
        key={v.id}
        id={`${listId}-${index}`}
        role="option"
        aria-selected={isActive}
        aria-disabled={!available || undefined}
        onClick={() => onActiveChange(v.id)}
        onDoubleClick={() => available && onChoose?.(v)}
        className={cn(
          "relative flex min-w-0 items-center gap-3 border-b border-border px-3 transition-colors duration-150",
          compact ? "min-h-12 py-2" : "min-h-14 py-2",
          isActive ? "bg-surface" : "hover:bg-surface/60",
          isActive && "before:absolute before:inset-y-2 before:left-0 before:w-0.5 before:rounded-full before:bg-accent",
        )}
      >
        {onPlay ? (
          <button
            type="button"
            tabIndex={-1}
            aria-label={isPlaying ? `Dừng nghe ${displayName(v)}` : `Nghe thử ${displayName(v)}`}
            onClick={(e) => { e.stopPropagation(); onPlay(v); }}
            className={cn(
              "inline-flex size-9 shrink-0 items-center justify-center rounded-full border transition-colors duration-150 max-sm:size-10",
              isPlaying ? "border-accent bg-accent-soft text-accent" : "border-border text-secondary-foreground hover:border-border-strong hover:text-foreground",
              !v.preview && !onPlay && "opacity-50",
            )}
          >
            {isPlaying && previewState === "making" ? <Loader2 aria-hidden className="size-4 animate-spin motion-reduce:animate-none" /> : isPlaying && previewState === "ready" ? <Pause aria-hidden className="size-4" /> : <Play aria-hidden className="size-4 translate-x-px" />}
          </button>
        ) : null}
        <div className="flex min-w-0 flex-1 flex-col">
          <span className={cn("truncate text-sm font-medium", available ? "text-foreground" : "text-muted-foreground")}>{displayName(v)}</span>
          <span className="truncate text-xs text-muted-foreground">{shortLine(v) || "\u00a0"}</span>
        </div>
        {note ? <Badge tone="warning" className="hidden max-w-[16rem] truncate sm:inline-flex">{note}</Badge> : null}
        {chosenId === v.id ? <Badge tone="accent"><Check aria-hidden className="size-3" />Đang chọn</Badge> : null}
        {onToggleFavourite ? (
          <button
            type="button"
            tabIndex={-1}
            aria-label={v.favourite ? `Bỏ yêu thích ${displayName(v)}` : `Yêu thích ${displayName(v)}`}
            aria-pressed={v.favourite}
            onClick={(e) => { e.stopPropagation(); onToggleFavourite(v); }}
            className="inline-flex size-9 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-surface hover:text-foreground"
          >
            <Star aria-hidden className={cn("size-4", v.favourite && "fill-accent text-accent")} />
          </button>
        ) : null}
        {showChoose ? (
          <Button size="sm" variant="ghost" tabIndex={-1} disabled={!available} aria-label={`Chọn ${displayName(v)}`} onClick={(e) => { e.stopPropagation(); onChoose?.(v); }}>
            Chọn
          </Button>
        ) : null}
        {isPlaying && previewMedia && previewState === "ready" ? (
          <div className="absolute inset-x-0 top-full z-10 bg-elevated px-3 pb-2 shadow-popover">
            <AudioPlayer media={previewMedia} variant="row" group="voices" />
          </div>
        ) : null}
        {isPlaying && previewState === "failed" && previewError ? (
          <p role="alert" className="absolute inset-x-3 top-full z-10 text-xs text-danger">{previewError}</p>
        ) : null}
      </div>
    );
  };

  return (
    <div
      role="listbox"
      tabIndex={0}
      aria-labelledby={labelledBy}
      aria-activedescendant={activeIndex >= 0 ? `${listId}-${activeIndex}` : undefined}
      onKeyDown={onKeyDown}
      onFocus={() => { if (!activeId && ordered[0]) onActiveChange(ordered[0].id); }}
      className="min-h-0 flex-1 overflow-y-auto outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
    >
      {ready.map((v, i) => renderRow(v, i))}
      {other.length > 0 ? (
        <div role="presentation" className="sticky top-0 z-[1] bg-background px-3 pt-4 pb-1.5 text-xs font-medium text-muted-foreground">
          Chưa dùng được ({other.length})
        </div>
      ) : null}
      {other.map((v, i) => renderRow(v, ready.length + i))}
    </div>
  );
}
