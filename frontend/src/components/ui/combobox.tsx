"use client";
import * as React from "react";
import { ChevronDown, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils/cn";
import { matchesQuery } from "./search-text";
import { useT } from "@/i18n";
import { uiMessages } from "./messages";

export type ComboboxOption = { value: string; label: string; group?: string; description?: string; keywords?: string; disabled?: boolean };

export type ComboboxProps = {
  id: string;
  label: string;
  options: ComboboxOption[];
  value: string | null;
  onValueChange: (value: string | null) => void;
  placeholder?: string;
  searchPlaceholder?: string;
  emptyLabel?: string;
  loadingLabel?: string;
  /** Async mode: parent fetches for the query and passes options + loading. */
  onQueryChange?: (query: string) => void;
  loading?: boolean;
  disabled?: boolean;
  invalid?: boolean;
  className?: string;
  "aria-describedby"?: string;
};

const ROW = 36;
const VIRTUAL_THRESHOLD = 80;

type Row = { kind: "group"; key: string; label: string } | { kind: "option"; key: string; option: ComboboxOption };

/**
 * Searchable single select. Keyboard: ArrowUp/Down, Home/End, Enter, Escape. Search ignores Vietnamese diacritics.
 * Groups are shown as headers. Lists over 80 rows are virtualised.
 */
export function Combobox({ id, label, options, value, onValueChange, placeholder: placeholderProp, searchPlaceholder: searchProp, emptyLabel: emptyProp, loadingLabel: loadingProp, onQueryChange, loading = false, disabled, invalid, className, ...aria }: ComboboxProps) {
  const t = useT(uiMessages);
  const placeholder = placeholderProp ?? t("select");
  const searchPlaceholder = searchProp ?? t("search");
  const emptyLabel = emptyProp ?? t("noResults");
  const loadingLabel = loadingProp ?? t("loading");
  const [open, setOpen] = React.useState(false);
  const [query, setQuery] = React.useState("");
  const [active, setActive] = React.useState(0);
  const rootRef = React.useRef<HTMLDivElement | null>(null);
  const listRef = React.useRef<HTMLDivElement | null>(null);
  const listId = `${id}-listbox`;
  const selected = options.find((o) => o.value === value);

  const filtered = React.useMemo(() => {
    if (onQueryChange) return options;
    return options.filter((o) => matchesQuery(`${o.label} ${o.description ?? ""} ${o.keywords ?? ""} ${o.group ?? ""}`, query));
  }, [options, query, onQueryChange]);

  const rows: Row[] = React.useMemo(() => {
    const out: Row[] = [];
    let lastGroup: string | undefined;
    for (const o of filtered) {
      if (o.group && o.group !== lastGroup) {
        out.push({ kind: "group", key: `g-${o.group}`, label: o.group });
        lastGroup = o.group;
      }
      out.push({ kind: "option", key: o.value, option: o });
    }
    return out;
  }, [filtered]);

  const optionRows = rows.map((r, i) => ({ r, i })).filter((x) => x.r.kind === "option" && !(x.r as Extract<Row, { kind: "option" }>).option.disabled);

  const virtual = rows.length > VIRTUAL_THRESHOLD;
  // Windowing: only rows near the viewport are mounted.
  const [scrollTop, setScrollTop] = React.useState(0);
  const viewport = 288;
  const first = virtual ? Math.max(0, Math.floor(scrollTop / ROW) - 8) : 0;
  const last = virtual ? Math.min(rows.length, Math.ceil((scrollTop + viewport) / ROW) + 8) : rows.length;

  const activeRowIndex = optionRows[active]?.i ?? -1;

  React.useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  React.useEffect(() => {
    if (!open || activeRowIndex < 0) return;
    if (virtual) {
      const list = listRef.current;
      if (!list) return;
      const top = activeRowIndex * ROW;
      if (top < list.scrollTop) list.scrollTop = top;
      else if (top + ROW > list.scrollTop + viewport) list.scrollTop = top + ROW - viewport;
    } else {
      document.getElementById(`${id}-opt-${activeRowIndex}`)?.scrollIntoView?.({ block: "nearest" });
    }
  }, [activeRowIndex, open, virtual, id]);

  const choose = (o: ComboboxOption) => {
    onValueChange(o.value);
    setOpen(false);
    setQuery("");
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (!open) setOpen(true);
      setActive((a) => Math.min(a + 1, optionRows.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (e.key === "Home") {
      setActive(0);
    } else if (e.key === "End") {
      setActive(Math.max(0, optionRows.length - 1));
    } else if (e.key === "Enter" && open) {
      e.preventDefault();
      const row = optionRows[active]?.r;
      if (row && row.kind === "option") choose(row.option);
    } else if (e.key === "Escape") {
      if (open) {
        e.preventDefault();
        setOpen(false);
      }
    }
  };

  const renderRow = (row: Row, index: number) => {
    if (row.kind === "group") {
      return (
        <div key={row.key} role="presentation" className="px-2 pt-2 pb-1 text-xs font-medium text-muted-foreground">
          {row.label}
        </div>
      );
    }
    const o = row.option;
    const isActive = index === activeRowIndex;
    const isSelected = o.value === value;
    return (
      <div
        key={row.key}
        id={`${id}-opt-${index}`}
        role="option"
        aria-selected={isSelected}
        aria-disabled={o.disabled || undefined}
        onMouseDown={(e) => e.preventDefault()}
        onClick={() => !o.disabled && choose(o)}
        onMouseEnter={() => {
          const pos = optionRows.findIndex((x) => x.i === index);
          if (pos >= 0) setActive(pos);
        }}
        className={cn(
          "flex min-h-9 cursor-pointer items-center justify-between gap-2 rounded-sm px-2 py-1.5 text-sm",
          isActive ? "bg-surface text-foreground" : "text-secondary-foreground",
          o.disabled && "cursor-not-allowed opacity-50",
        )}
      >
        <span className="flex min-w-0 flex-col">
          <span className="truncate">{o.label}</span>
          {o.description ? <span className="truncate text-xs text-muted-foreground">{o.description}</span> : null}
        </span>
        {isSelected ? <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-accent" /> : null}
      </div>
    );
  };

  return (
    <div ref={rootRef} className={cn("relative", className)}>
      <div
        className={cn(
          "flex h-9 items-center gap-2 rounded-md border border-input-border bg-surface px-3 transition-colors duration-150 focus-within:ring-2 focus-within:ring-ring/40 has-[input:disabled]:opacity-50 aria-[invalid=true]:border-danger",
          invalid && "border-danger",
        )}
        aria-invalid={invalid || undefined}
      >
        <input
          id={id}
          role="combobox"
          aria-label={label}
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={open && activeRowIndex >= 0 ? `${id}-opt-${activeRowIndex}` : undefined}
          aria-describedby={aria["aria-describedby"]}
          disabled={disabled}
          autoComplete="off"
          placeholder={open ? searchPlaceholder : selected ? undefined : placeholder}
          value={open ? query : selected?.label ?? ""}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
            setOpen(true);
            onQueryChange?.(e.target.value);
          }}
          onKeyDown={onKeyDown}
          className="min-w-0 flex-1 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground"
        />
        {loading ? <Loader2 aria-label={loadingLabel} className="size-4 animate-spin text-muted-foreground motion-reduce:animate-none" /> : <ChevronDown aria-hidden className="size-4 text-muted-foreground" />}
      </div>
      {open ? (
        <div
          ref={listRef}
          onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}
          id={listId}
          role="listbox"
          aria-label={label}
          className="absolute z-(--z-popover) mt-1 max-h-72 w-full overflow-y-auto rounded-lg border border-border bg-elevated p-1 shadow-popover"
        >
          {loading && rows.length === 0 ? <p className="px-2 py-3 text-sm text-muted-foreground">{loadingLabel}</p> : null}
          {!loading && rows.length === 0 ? <p className="px-2 py-3 text-sm text-muted-foreground">{emptyLabel}</p> : null}
          {virtual ? (
            <div style={{ height: rows.length * ROW, position: "relative" }}>
              {rows.slice(first, last).map((row, k) => (
                <div key={row.key} style={{ position: "absolute", top: 0, left: 0, width: "100%", height: ROW, transform: `translateY(${(first + k) * ROW}px)` }}>
                  {renderRow(row, first + k)}
                </div>
              ))}
            </div>
          ) : (
            rows.map((r, i) => renderRow(r, i))
          )}
        </div>
      ) : null}
    </div>
  );
}
