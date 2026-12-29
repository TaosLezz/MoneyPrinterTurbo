"use client";

import { useLayoutEffect, useRef } from "react";
import { ArrowDown, ArrowUp, Copy, Layers, Scissors, SlidersHorizontal, Trash2 } from "lucide-react";

import { IconButton } from "@/components/ui";
import { cn } from "@/lib/utils/cn";
import { useT } from "@/i18n";
import { usePreferences } from "@/stores/preferences";
import { lineSeconds, type Line } from "./editor-model";
import { formatSeconds } from "./format";
import { messages } from "./messages";

/** One scene of the script as a row of the document: number, text that grows with its content, duration, actions on hover or focus. */
export function SceneRow({
  index,
  line,
  total,
  active,
  onActivate,
  onTextChange,
  onTextKey,
  onCaret,
  onSplit,
  onMerge,
  onMove,
  onDuplicate,
  onRemove,
  onProperties,
  showProperties,
}: {
  index: number;
  line: Line;
  total: number;
  active: boolean;
  onActivate: () => void;
  onTextChange: (text: string) => void;
  onTextKey: (event: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  /** Remember where the cursor is, so that split uses it even after the button took the focus. */
  onCaret: (offset: number) => void;
  onSplit: () => void;
  onMerge: () => void;
  onMove: (to: number) => void;
  onDuplicate: () => void;
  onRemove: () => void;
  onProperties: () => void;
  /** Phones only: a button that opens the scene's properties. */
  showProperties: boolean;
}) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const area = useRef<HTMLTextAreaElement | null>(null);

  // Grow with the content: the row is as tall as its text, never a box inside a box.
  useLayoutEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [line.text]);

  const number = index + 1;
  return (
    <li
      data-active={active || undefined}
      className={cn(
        "group relative grid grid-cols-[2rem_minmax(0,1fr)_4.5rem] items-start gap-x-2 rounded-md py-2 pl-1 pr-2 transition-colors",
        active ? "bg-surface" : "hover:bg-surface",
      )}
    >
      {active ? <span aria-hidden className="absolute -left-2 top-2 bottom-2 w-0.5 rounded-full bg-accent" /> : null}
      <span className={cn("pt-1.5 text-center font-mono text-xs tabular-nums", active ? "text-accent" : "text-muted-foreground")}>{number}</span>
      <textarea
        ref={area}
        aria-label={`${t("sceneText")} ${number}`}
        value={line.text}
        rows={1}
        placeholder={t("scenePlaceholder")}
        onFocus={onActivate}
        onSelect={(event) => onCaret(event.currentTarget.selectionStart)}
        onKeyUp={(event) => onCaret(event.currentTarget.selectionStart)}
        onClick={(event) => onCaret(event.currentTarget.selectionStart)}
        onChange={(event) => onTextChange(event.target.value)}
        onKeyDown={onTextKey}
        className="block min-w-0 resize-none overflow-hidden rounded-md border border-transparent bg-transparent px-2 py-1.5 text-base leading-7 text-foreground outline-none placeholder:text-muted-foreground hover:border-border focus:border-border-strong focus:bg-elevated focus-visible:ring-2 focus-visible:ring-ring/50"
      />
      <span className="pt-2 text-right font-mono text-xs whitespace-nowrap tabular-nums text-muted-foreground">{formatSeconds(lineSeconds(line), locale)}</span>
      {/* Desktop: the actions float over the row's right edge on hover or focus, so the text keeps its width. Phones: one row under the text. */}
      <div className="col-span-full flex flex-wrap items-center gap-0.5 pl-10 md:absolute md:right-2 md:top-1.5 md:col-span-auto md:flex-nowrap md:rounded-md md:border md:border-border md:bg-elevated md:p-0.5 md:pl-0.5 md:opacity-0 md:shadow-sm md:transition-opacity md:group-focus-within:opacity-100 md:group-hover:opacity-100 md:pointer-events-none md:group-hover:pointer-events-auto md:group-focus-within:pointer-events-auto">
        <IconButton label={t("splitScene")} size="sm" className="size-8 px-0" onClick={onSplit}><Scissors aria-hidden className="size-4" /></IconButton>
        <IconButton label={t("mergeScene")} size="sm" className="size-8 px-0" onClick={onMerge} disabled={number >= total}><Layers aria-hidden className="size-4" /></IconButton>
        <IconButton label={t("moveUp")} size="sm" className="size-8 px-0" onClick={() => onMove(index - 1)} disabled={index === 0}><ArrowUp aria-hidden className="size-4" /></IconButton>
        <IconButton label={t("moveDown")} size="sm" className="size-8 px-0" onClick={() => onMove(index + 1)} disabled={number >= total}><ArrowDown aria-hidden className="size-4" /></IconButton>
        <IconButton label={t("duplicateScene")} size="sm" className="size-8 px-0" onClick={onDuplicate}><Copy aria-hidden className="size-4" /></IconButton>
        <IconButton label={t("removeScene")} size="sm" className="size-8 px-0 hover:text-danger" onClick={onRemove}><Trash2 aria-hidden className="size-4" /></IconButton>
        {showProperties ? (
          <IconButton label={t("properties")} size="sm" className="size-8 px-0 md:hidden" onClick={onProperties}><SlidersHorizontal aria-hidden className="size-4" /></IconButton>
        ) : null}
      </div>
    </li>
  );
}
