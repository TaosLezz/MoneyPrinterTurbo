"use client";
import * as React from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { Check } from "lucide-react";
import { AudioLines } from "lucide-react";
import { Thumbnail, Waveform, canHover, PREVIEW_DELAY_MS } from "@/components/ui/media";
import { fetchPeaks } from "@/components/ui/media/peaks";
import { Badge } from "@/components/ui/badge";
import { formatDateTime, formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils/cn";
import { useT } from "@/i18n";
import type { LibraryItem } from "./api";
import { messages } from "./messages";
import { clickSelect, isSelected, moveFocus, selectAll, toggleFocus, type Modifiers, type Selection } from "./selection";
import type { LibraryView } from "./url-state";

const GAP = 12;
const CARD_MIN = 170;
const GRID_ROW = 252;
const LIST_ROW = 84;
const LIST_ASPECT = 16 / 9;

/**
 * One box shape for every tile of the grid, so a row that mixes portrait and landscape has no holes.
 * A list with sound files only has no pictures: a wide, low box keeps it dense.
 */
export function tileAspect(items: LibraryItem[]): number {
  return items.length > 0 && items.every((item) => item.kind === "audio") ? 3 : 1;
}

/**
 * A sound file's tile: its waveform when the peaks route answers, otherwise a plain icon in the same box.
 * Peaks are fetched only once the tile scrolls into view, so a long list does not request them all.
 */
function AudioThumb({ item, aspect, className }: { item: LibraryItem; aspect: number; className?: string }) {
  const ref = React.useRef<HTMLDivElement | null>(null);
  // Without IntersectionObserver the tile counts as visible from the start.
  const [visible, setVisible] = React.useState(() => typeof IntersectionObserver === "undefined");
  const [peaks, setPeaks] = React.useState<number[] | null>(null);
  const media = item.media;

  React.useEffect(() => {
    const node = ref.current;
    if (!node || visible) return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        setVisible(true);
        observer.disconnect();
      }
    }, { rootMargin: "200px" });
    observer.observe(node);
    return () => observer.disconnect();
  }, [visible]);

  React.useEffect(() => {
    if (!visible || !media) return;
    const controller = new AbortController();
    void fetchPeaks(media, 120, controller.signal).then((value) => {
      if (!controller.signal.aborted) setPeaks(value);
    });
    return () => controller.abort();
  }, [visible, media]);

  return (
    <div ref={ref} style={{ aspectRatio: String(aspect) }} className={cn("relative flex w-full items-center justify-center overflow-hidden rounded-sm bg-surface text-muted-foreground", className)}>
      {peaks ? (
        <Waveform peaks={peaks} className="size-full max-h-16 px-3 py-2 text-accent" label={item.title} />
      ) : (
        <AudioLines className="size-6" aria-hidden />
      )}
    </div>
  );
}

/** Duration and ratio in Geist Mono, tabular figures: the time is always set the same way. */
export function ItemMeta({ item }: { item: LibraryItem }) {
  return (
    <p className="flex min-w-0 items-center gap-2 font-mono text-xs tabular-nums text-muted-foreground">
      {item.kind !== "image" && item.duration != null ? <span>{formatDuration(item.duration)}</span> : null}
      {item.ratio ? <span>{item.ratio}</span> : null}
    </p>
  );
}

/** Only a real problem gets colour. Waiting for analysis is normal, so it stays neutral. */
function stateTone(item: LibraryItem): "neutral" | "warning" | "danger" {
  if (item.state === "error") return "danger";
  if (item.state === "missing" || item.state === "unknown") return "warning";
  return "neutral";
}

/** Shows a state only when the person must act: a finished or waiting item shows nothing. */
function StateBadge({ item }: { item: LibraryItem }) {
  if (item.state === "done" || item.state === "pending" || item.state === "processing") return null;
  return <Badge tone={stateTone(item)}>{item.state_label}</Badge>;
}

export interface LibraryListProps {
  items: LibraryItem[];
  total: number;
  view: LibraryView;
  hasNext: boolean;
  loadingMore: boolean;
  onLoadMore: () => void;
  selection: Selection;
  onSelection: (next: Selection) => void;
  /** Click without modifiers opens the item in the details pane. */
  onOpen: (id: string) => void;
  openId: string | null;
  /** When set, a heading row starts each run of items with the same topic ("Chưa có chủ đề" last). */
  groupByTopic?: boolean;
}

/** One virtual row: a heading, or a run of up to `columns` items of one group. */
type DisplayRow =
  | { kind: "header"; key: string; label: string }
  | { kind: "items"; key: string; start: number; end: number };

const HEADER_ROW = 40;

/**
 * Chunks items into display rows. Without grouping every `columns` items form a row. With grouping each
 * topic starts a new heading and its own rows, so a grid never mixes two topics in one row.
 */
export function buildDisplayRows(items: LibraryItem[], columns: number, groupByTopic: boolean, noTopic: string): { rows: DisplayRow[]; rowOfIndex: number[] } {
  const rows: DisplayRow[] = [];
  const rowOfIndex: number[] = new Array(items.length);
  const topicOf = (item: LibraryItem) => (item.topic ?? "").trim();
  let i = 0;
  while (i < items.length) {
    let end = i + 1;
    if (groupByTopic) {
      const topic = topicOf(items[i]);
      while (end < items.length && topicOf(items[end]) === topic) end += 1;
      rows.push({ kind: "header", key: `h-${i}`, label: topic || noTopic });
    } else {
      end = items.length;
    }
    for (let start = i; start < end; start += columns) {
      const stop = Math.min(start + columns, end);
      const rowIndex = rows.length;
      rows.push({ kind: "items", key: `r-${start}`, start, end: stop });
      for (let k = start; k < stop; k += 1) rowOfIndex[k] = rowIndex;
    }
    i = end;
  }
  return { rows, rowOfIndex };
}

/**
 * Virtualised grid or list. Keyboard: arrows move, Shift extends, Space toggles, Enter opens, Escape clears,
 * Ctrl or Cmd with A selects everything loaded. Keyset paging: the next page loads near the end.
 */
export function LibraryList({ items, view, hasNext, loadingMore, onLoadMore, selection, onSelection, onOpen, openId, groupByTopic = false }: LibraryListProps) {
  const t = useT(messages);
  const scroller = React.useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = React.useState(0);
  const reduced = usePrefersReducedMotion();

  React.useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const observer = new ResizeObserver(() => setWidth(el.clientWidth));
    observer.observe(el);
    setWidth(el.clientWidth);
    return () => observer.disconnect();
  }, []);

  const columns = view === "grid" ? Math.max(1, Math.floor((width + GAP) / (CARD_MIN + GAP))) : 1;
  const ids = React.useMemo(() => items.map((i) => i.id), [items]);
  const { rows: displayRows, rowOfIndex } = React.useMemo(
    () => buildDisplayRows(items, columns, groupByTopic, t("noTopic")),
    [items, columns, groupByTopic, t],
  );
  const rowCount = displayRows.length;
  const aspect = view === "grid" ? tileAspect(items) : LIST_ASPECT;

  // TanStack Virtual returns functions the React Compiler cannot memoise; the list is correct without it.
  // eslint-disable-next-line react-hooks/incompatible-library
  const virtualizer = useVirtualizer({
    count: rowCount,
    getScrollElement: () => scroller.current,
    estimateSize: (index) => (displayRows[index]?.kind === "header" ? HEADER_ROW : view === "grid" ? GRID_ROW : LIST_ROW),
    overscan: 4,
    getItemKey: (index) => `${view}-${columns}-${displayRows[index]?.key ?? index}`,
  });

  const virtualRows = virtualizer.getVirtualItems();
  const lastRow = virtualRows.length ? virtualRows[virtualRows.length - 1].index : -1;
  React.useEffect(() => {
    if (hasNext && !loadingMore && lastRow >= rowCount - 3) onLoadMore();
  }, [hasNext, loadingMore, lastRow, rowCount, onLoadMore]);

  const focusIndex = selection.focus ? ids.indexOf(selection.focus) : -1;
  const scrollToFocus = (index: number) => {
    if (index < 0) return;
    const row = rowOfIndex[index];
    if (row !== undefined) virtualizer.scrollToIndex(row, { align: "auto" });
  };

  const previousOpen = React.useRef(openId);
  React.useEffect(() => {
    const closed = previousOpen.current && !openId;
    previousOpen.current = openId;
    if (!closed) return;
    const row = rowOfIndex[focusIndex];
    if (row !== undefined) virtualizer.scrollToIndex(row, { align: "auto" });
    // The listbox owns keyboard focus. aria-activedescendant identifies the tile.
    scroller.current?.querySelector<HTMLElement>('[role="listbox"]')?.focus({ preventScroll: true });
  }, [openId, focusIndex, rowOfIndex, virtualizer]);

  const pick = (id: string, mods: Modifiers) => {
    const next = clickSelect(selection, ids, id, mods);
    onSelection(next);
    if (!mods.additive && !mods.shift) onOpen(id);
  };

  const onKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (ids.length === 0) return;
    const mod = event.ctrlKey || event.metaKey;
    let next: Selection | null = null;
    switch (event.key) {
      case "ArrowRight":
        next = moveFocus(selection, ids, 1, event.shiftKey);
        break;
      case "ArrowLeft":
        next = moveFocus(selection, ids, -1, event.shiftKey);
        break;
      case "ArrowDown":
        next = moveFocus(selection, ids, 1, event.shiftKey, columns);
        break;
      case "ArrowUp":
        next = moveFocus(selection, ids, -1, event.shiftKey, columns);
        break;
      case "Home":
        next = moveFocus(selection, ids, -ids.length, event.shiftKey);
        break;
      case "End":
        next = moveFocus(selection, ids, ids.length, event.shiftKey);
        break;
      case " ":
        next = toggleFocus(selection);
        break;
      case "Enter":
        if (selection.focus) onOpen(selection.focus);
        event.preventDefault();
        return;
      case "Escape":
        if (openId) return; // the first Escape closes the open details, the next one clears the selection
        onSelection({ ids: [], anchor: null, focus: null });
        return;
      case "a":
      case "A":
        if (mod) {
          onSelection(selectAll(ids));
          event.preventDefault();
          return;
        }
        return;
      default:
        return;
    }
    event.preventDefault();
    if (next) {
      onSelection(next);
      const index = next.focus ? ids.indexOf(next.focus) : -1;
      scrollToFocus(index);
    }
  };

  const activeId = focusIndex >= 0 ? `lib-item-${ids[focusIndex]}` : undefined;

  return (
    // On phones the selection bar is fixed to the bottom: leave room so the last row stays reachable.
    <div ref={scroller} className={cn("relative min-h-0 flex-1 overflow-y-auto overscroll-contain", selection.ids.length > 0 && "max-sm:pb-[40vh]")}>
      {/* Only options may be inside the listbox; paging controls sit outside it. */}
      <div
        role="listbox"
        aria-label={t("title")}
        aria-multiselectable="true"
        aria-activedescendant={activeId}
        tabIndex={0}
        onKeyDown={onKeyDown}
        className="relative rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
        style={{ height: virtualizer.getTotalSize() }}
      >
        {virtualRows.map((row) => {
          const display = displayRows[row.index];
          if (!display) return null;
          if (display.kind === "header") {
            return (
              <div
                key={row.key}
                role="presentation"
                data-index={row.index}
                ref={virtualizer.measureElement}
                className="absolute left-0 top-0 w-full pb-1 pt-3"
                style={{ transform: `translateY(${row.start}px)` }}
              >
                <p className="text-sm font-medium text-muted-foreground">{display.label}</p>
              </div>
            );
          }
          const start = display.start;
          const rowItems = items.slice(display.start, display.end);
          return (
            <div
              key={row.key}
              role="presentation"
              data-index={row.index}
              ref={virtualizer.measureElement}
              className={cn("absolute left-0 top-0 w-full pb-3", view === "list" && "pb-1")}
              style={{ transform: `translateY(${row.start}px)` }}
            >
              <div role="presentation" className={cn(view === "grid" ? "grid gap-3" : "flex flex-col gap-1")} style={view === "grid" ? { gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` } : undefined}>
                {rowItems.map((item, offset) => {
                  const index = start + offset;
                  return (
                    <LibraryCard
                      key={item.id}
                      item={item}
                      view={view}
                      aspect={aspect}
                      index={index}
                      selected={isSelected(selection, item.id)}
                      focused={selection.focus === item.id}
                      open={openId === item.id}
                      previewOff={reduced}
                      onPick={pick}
                    />
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
      {loadingMore ? <p className="py-3 text-center text-sm text-muted-foreground">{t("loadingMore")}</p> : null}
      {hasNext && !loadingMore ? (
        <div className="flex justify-center py-3">
          <button type="button" className="text-sm text-accent underline-offset-4 hover:underline" onClick={onLoadMore}>
            {t("loadMore")}
          </button>
        </div>
      ) : null}
    </div>
  );
}

function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = React.useState(false);
  React.useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return reduced;
}

interface LibraryCardProps {
  item: LibraryItem;
  view: LibraryView;
  aspect: number;
  index: number;
  selected: boolean;
  focused: boolean;
  open: boolean;
  previewOff: boolean;
  onPick: (id: string, mods: Modifiers) => void;
}

/**
 * One item. The whole card is one target: click opens it, Shift and Ctrl/Cmd select, and the checkbox works
 * on touch screens. The hover preview mounts a muted video only for the card under the pointer, after a short delay.
 */
const LibraryCard = React.memo(function LibraryCard({ item, view, aspect, selected, focused, open, previewOff, onPick }: LibraryCardProps) {
  const [previewing, setPreviewing] = React.useState(false);
  const timer = React.useRef<ReturnType<typeof setTimeout> | null>(null);
  const clear = () => {
    if (timer.current !== null) clearTimeout(timer.current);
    timer.current = null;
  };
  React.useEffect(() => clear, []);

  const canPreview = item.kind === "video" || item.kind === "clip";
  const previewable = canPreview && !!item.media && !previewOff;
  const start = () => {
    if (!previewable || !canHover()) return;
    clear();
    timer.current = setTimeout(() => setPreviewing(true), PREVIEW_DELAY_MS);
  };
  const stop = () => {
    clear();
    setPreviewing(false);
  };

  const onClick = (event: React.MouseEvent<HTMLDivElement>) => {
    const box = (event.target as HTMLElement).closest("[data-check]");
    if (box) {
      onPick(item.id, { additive: true });
      return;
    }
    onPick(item.id, { shift: event.shiftKey, additive: event.ctrlKey || event.metaKey });
  };

  const checkbox = (
    // Not a control of its own: the option is the target, so there is no nested interactive element.
    // Touch users tap the box; keyboard users use Space. The click is read in onClick below.
    <span
      data-check
      aria-hidden
      className={cn(
        "absolute left-2 top-2 z-20 flex size-7 cursor-pointer items-center justify-center rounded-xs border bg-background/85 transition-opacity",
        selected ? "border-accent bg-accent text-accent-foreground" : "border-border-strong text-transparent",
        // Hidden until the pointer or keyboard is near it; always there on touch screens or when selected.
        !selected && "opacity-0 group-hover:opacity-100 focus-within:opacity-100 pointer-coarse:opacity-100",
      )}
    >
      <Check className="size-4" aria-hidden />
    </span>
  );

  const media = (
    <div className="relative" onPointerEnter={start} onPointerLeave={stop} onFocus={start} onBlur={stop}>
      {previewing && item.media ? (
        <video
          src={item.media.url}
          muted
          autoPlay
          loop
          playsInline
          preload="metadata"
          aria-hidden
          className="absolute inset-0 z-10 size-full rounded-sm bg-surface object-contain"
        />
      ) : null}
      {kindOf(item) === "audio" ? (
        <AudioThumb item={item} aspect={aspect} className={view === "list" ? "w-24 shrink-0" : undefined} />
      ) : (
        <Thumbnail
          src={item.media?.poster ?? null}
          kind={kindOf(item)}
          alt={item.title}
          aspect={aspect}
          fit="contain"
          className={view === "list" ? "w-24 shrink-0" : undefined}
        />
      )}
    </div>
  );

  const shell = cn(
    "group relative flex min-w-0 cursor-pointer rounded-md border outline-none transition-colors",
    view === "grid" ? "flex-col gap-2 border-transparent p-1" : "flex-row items-center gap-3 border-border bg-surface p-2",
    selected ? "border-accent bg-accent-soft" : view === "grid" ? "hover:bg-surface" : "hover:border-border-strong",
    open && !selected && "border-accent",
    focused && "ring-2 ring-ring ring-offset-1 ring-offset-background",
  );

  return (
    <div
      id={`lib-item-${item.id}`}
      role="option"
      aria-selected={selected}
      data-selected={selected || undefined}
      className={shell}
      onClick={onClick}
    >
      {view === "grid" ? (
        <>
          <div className="relative">
            {checkbox}
            {media}
          </div>
          <div className="flex min-w-0 flex-col gap-1 px-1 pb-1">
            <p title={item.title} className="truncate text-sm font-medium leading-5 text-foreground">{item.title}</p>
            <div className="flex min-w-0 items-center justify-between gap-2">
              <ItemMeta item={item} />
              <StateBadge item={item} />
            </div>
          </div>
        </>
      ) : (
        <>
          <div className="relative flex shrink-0 items-center">
            {checkbox}
            {media}
          </div>
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <p title={item.title} className="truncate text-sm font-medium text-foreground">{item.title}</p>
            <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
              <span>{item.kind_label}</span>
              <ItemMeta item={item} />
              {item.created_at ? <span className="hidden sm:inline">{formatDateTime(new Date(item.created_at))}</span> : null}
              {item.topic ? <span className="hidden md:inline">{item.topic}</span> : null}
              <StateBadge item={item} />
            </div>
          </div>
        </>
      )}
    </div>
  );
});

function kindOf(item: LibraryItem): "video" | "audio" | "image" | "text" | "file" {
  if (item.kind === "audio") return "audio";
  if (item.kind === "image") return "image";
  if (item.kind === "script") return "text";
  if (item.kind === "video" || item.kind === "clip") return "video";
  return "file";
}
