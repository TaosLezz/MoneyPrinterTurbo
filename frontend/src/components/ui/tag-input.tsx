"use client";
import * as React from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/utils/cn";
import { useT } from "@/i18n";
import { uiMessages } from "./messages";

/** Free tags. Enter or comma adds, Backspace on an empty field removes the last tag. */
export function TagInput({ id, label, value, onValueChange, max = 20, placeholder, removeLabel, disabled, className }: { id: string; label: string; value: string[]; onValueChange: (v: string[]) => void; max?: number; placeholder?: string; removeLabel?: string; disabled?: boolean; className?: string }) {
  const tr = useT(uiMessages);
  const [draft, setDraft] = React.useState("");
  const add = (raw: string) => {
    const t = raw.trim().replace(/,$/, "").trim();
    if (!t || value.includes(t) || value.length >= max) return;
    onValueChange([...value, t]);
    setDraft("");
  };
  return (
    <div className={cn("flex min-h-9 flex-wrap items-center gap-1.5 rounded-md border border-input-border bg-surface px-2 py-1 focus-within:ring-2 focus-within:ring-ring/40", className)}>
      {value.map((t) => (
        <span key={t} className="inline-flex items-center gap-1 rounded-xs border border-border bg-elevated py-0.5 pr-1 pl-2 text-xs text-foreground">
          {t}
          <button type="button" aria-label={`${removeLabel ?? tr("removeTag")}: ${t}`} disabled={disabled} onClick={() => onValueChange(value.filter((x) => x !== t))} className="inline-flex size-5 items-center justify-center rounded-xs text-muted-foreground hover:text-foreground">
            <X className="size-3" aria-hidden />
          </button>
        </span>
      ))}
      <input
        id={id}
        aria-label={label}
        value={draft}
        disabled={disabled || value.length >= max}
        placeholder={value.length === 0 ? placeholder : undefined}
        onChange={(e) => {
          if (e.target.value.endsWith(",")) add(e.target.value);
          else setDraft(e.target.value);
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            add(draft);
          } else if (e.key === "Backspace" && !draft && value.length) {
            onValueChange(value.slice(0, -1));
          }
        }}
        onBlur={() => add(draft)}
        className="h-7 min-w-24 flex-1 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground"
      />
    </div>
  );
}
