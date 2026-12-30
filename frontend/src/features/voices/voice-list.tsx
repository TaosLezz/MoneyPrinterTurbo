"use client";
import * as React from "react";
import { Play, Pause, Star, Loader2, Check } from "lucide-react";
import { AudioPlayer, type MediaRef } from "@/components/ui/media";
import { Badge, Button } from "@/components/ui";
import { cn } from "@/lib/utils/cn";
import type { VoiceOut } from "./api";
import { displayName, shortLine } from "./names";
import { orderForList } from "./facets";
import { useT } from "@/i18n";
import { messages } from "./messages";
import { usePreferences } from "@/stores/preferences";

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
export function stateNote(v: VoiceOut, fallback: string = messages.vi.notUsableShort): string | null {
  if (v.state === "ready") return null;
  const why = v.reason || fallback;
  return why;
}

/**
 * Dense, keyboard-first rows. ↑/↓ move, Home/End jump, Space plays the preview, F favourite,
 * C adds to comparison, Enter chooses. Unavailable voices stay visible, after the ready ones.
 *
 * Structure: the listbox holds only the options (text and state). The buttons sit in a sibling column
 * with the same fixed row height, so no interactive control is nested in an option or a listbox.
 */
export function VoiceList({
  items, activeId, onActiveChange, playingId = null, previewState = "idle", previewMedia = null, previewError, onPlay,
  onToggleFavourite, onChoose, onCompare, chosenId, labelledBy, compact = false, showChoose = false,
}: VoiceListProps) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const { ready, other } = orderForList(items);
  const ordered = [...ready, ...other];
  const listId = React.useId();
  const activeIndex = ordered.findIndex((v) => v.id === activeId);
  const activeVoice = activeIndex >= 0 ? ordered[activeIndex] : undefined;
  const rowHeight = compact ? "h-12" : "h-14";
  const playing = ordered.find((v) => v.id === playingId) ?? null;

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

  const option = (v: VoiceOut, index: number) => {
    const isActive = v.id === activeId;
    const available = v.state === "ready";
    const note = stateNote(v, t("notUsableShort"));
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
          rowHeight,
          isActive ? "bg-surface" : "hover:bg-hover",
          isActive && "before:absolute before:inset-y-2 before:left-0 before:w-0.5 before:rounded-full before:bg-accent",
        )}
      >
        <div className="flex min-w-0 flex-1 flex-col">
          <span className={cn("truncate text-sm font-medium", available ? "text-foreground" : "text-muted-foreground")}>{displayName(v)}</span>
          <span className="truncate text-xs text-muted-foreground">{shortLine(v, locale) || "\u00a0"}</span>
        </div>
        {note ? <Badge tone="warning" className="hidden max-w-[16rem] truncate sm:inline-flex">{note}</Badge> : null}
        {chosenId === v.id ? <Badge tone="accent"><Check aria-hidden className="size-3" />{t("chosenBadge")}</Badge> : null}
      </div>
    );
  };

  const actions = (v: VoiceOut) => {
    const isActive = v.id === activeId;
    const isPlaying = v.id === playingId;
    const available = v.state === "ready";
    return (
      <div
        key={v.id}
        className={cn("flex items-center justify-end gap-1 border-b border-border pr-2", rowHeight, isActive ? "bg-surface" : "")}
      >
        {onPlay ? (
          <button
            type="button"
            tabIndex={-1}
            aria-label={isPlaying ? t("stopNamed", { name: displayName(v) }) : t("playNamed", { name: displayName(v) })}
            onClick={() => onPlay(v)}
            className={cn(
              "inline-flex size-10 shrink-0 items-center justify-center rounded-full border transition-colors duration-150",
              isPlaying ? "border-accent bg-accent-soft text-accent" : "border-border text-secondary-foreground hover:border-border-strong hover:text-foreground",
            )}
          >
            {isPlaying && previewState === "making" ? <Loader2 aria-hidden className="size-4 animate-spin motion-reduce:animate-none" /> : isPlaying && previewState === "ready" ? <Pause aria-hidden className="size-4" /> : <Play aria-hidden className="size-4 translate-x-px" />}
          </button>
        ) : null}
        {onToggleFavourite ? (
          <button
            type="button"
            tabIndex={-1}
            aria-label={v.favourite ? t("unfavNamed", { name: displayName(v) }) : t("favNamed", { name: displayName(v) })}
            aria-pressed={v.favourite}
            onClick={() => onToggleFavourite(v)}
            className="inline-flex size-10 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-hover hover:text-foreground"
          >
            <Star aria-hidden className={cn("size-4", v.favourite && "fill-accent text-accent")} />
          </button>
        ) : null}
        {showChoose ? (
          <Button size="sm" variant="ghost" tabIndex={-1} disabled={!available} aria-label={t("chooseNamed", { name: displayName(v) })} onClick={() => onChoose?.(v)}>
            {t("chooseShort")}
          </Button>
        ) : null}
      </div>
    );
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex min-h-0 flex-1 items-start overflow-y-auto">
        <div
          role="listbox"
          tabIndex={0}
          aria-labelledby={labelledBy}
          aria-activedescendant={activeIndex >= 0 ? `${listId}-${activeIndex}` : undefined}
          onKeyDown={onKeyDown}
          onFocus={() => { if (!activeId && ordered[0]) onActiveChange(ordered[0].id); }}
          className="min-w-0 flex-1 outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
        >
          {ordered.map((v, i) => option(v, i))}
        </div>
        <div className={cn("flex shrink-0 flex-col", showChoose ? "w-[15rem]" : "w-[7.5rem]")} aria-hidden={false}>
          {ordered.map((v) => actions(v))}
        </div>
      </div>
      {playing && previewState === "ready" && previewMedia ? (
        <div className="border-t border-border bg-elevated px-3 py-2">
          <p className="mb-1 truncate text-xs text-muted-foreground">{t("nowPlaying", { name: displayName(playing) })}</p>
          <AudioPlayer key={previewMedia.url} media={previewMedia} variant="row" group="voices" autoPlay onEnded={() => onPlay?.(playing)} />
        </div>
      ) : null}
      {playing && previewState === "failed" && previewError ? (
        <p role="alert" className="border-t border-border px-3 py-2 text-xs text-danger">{previewError}</p>
      ) : null}
    </div>
  );
}
