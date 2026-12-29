"use client";
import * as React from "react";
import { ChevronDown } from "lucide-react";
import { Checkbox } from "./checkbox";
import { Popover, PopoverContent, PopoverTrigger } from "./popover";
import { cn } from "@/lib/utils/cn";
import { useT } from "@/i18n";
import { uiMessages } from "./messages";

export type MultiSelectOption = { value: string; label: string; description?: string };

/** Several choices from a short list, shown as a count. Use Combobox for long lists. */
export function MultiSelect({ id, label, options, value, onValueChange, placeholder, summary, disabled, className }: { id: string; label: string; options: MultiSelectOption[]; value: string[]; onValueChange: (v: string[]) => void; placeholder?: string; summary?: (n: number) => string; disabled?: boolean; className?: string }) {
  const t = useT(uiMessages);
  const names = options.filter((o) => value.includes(o.value)).map((o) => o.label);
  const text = value.length === 0 ? (placeholder ?? t("select")) : summary ? summary(value.length) : names.join(", ");
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button id={id} type="button" aria-label={label} disabled={disabled} className={cn("flex h-9 w-full items-center justify-between gap-2 rounded-md border border-input-border bg-surface px-3 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/40 disabled:opacity-50", className)}>
          <span className={cn("truncate", value.length === 0 && "text-muted-foreground")}>{text}</span>
          <ChevronDown aria-hidden className="size-4 shrink-0 text-muted-foreground" />
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-72 p-1">
        <ul role="group" aria-label={label} className="flex flex-col">
          {options.map((o) => (
            <li key={o.value}>
              <label className="flex min-h-9 cursor-pointer items-start gap-3 rounded-sm px-2 py-2 hover:bg-hover">
                <Checkbox
                  className="mt-0.5"
                  checked={value.includes(o.value)}
                  onCheckedChange={(c) => onValueChange(c === true ? [...value, o.value] : value.filter((x) => x !== o.value))}
                />
                <span className="flex flex-col">
                  <span className="text-sm text-foreground">{o.label}</span>
                  {o.description ? <span className="text-xs text-muted-foreground">{o.description}</span> : null}
                </span>
              </label>
            </li>
          ))}
        </ul>
      </PopoverContent>
    </Popover>
  );
}
