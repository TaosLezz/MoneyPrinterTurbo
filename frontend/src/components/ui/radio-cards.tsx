"use client";
import * as React from "react";
import { RadioGroup as RadioPrimitive } from "radix-ui";
import { cn } from "@/lib/utils/cn";

export type RadioCardOption = {
  value: string;
  title: string;
  description?: string;
  /** Optional picture, already available (never a placeholder fake). */
  thumbnail?: React.ReactNode;
  disabled?: boolean;
  /** Why it is disabled, shown under the card. */
  disabledReason?: string;
};

export function RadioCards({ label, value, onValueChange, options, columns = 2, className }: { label: string; value: string; onValueChange: (v: string) => void; options: RadioCardOption[]; columns?: 1 | 2 | 3; className?: string }) {
  return (
    <RadioPrimitive.Root aria-label={label} value={value} onValueChange={onValueChange} className={cn("grid gap-3", columns === 1 ? "grid-cols-1" : columns === 2 ? "sm:grid-cols-2" : "sm:grid-cols-3", className)}>
      {options.map((o) => (
        <div key={o.value} className="flex flex-col">
          <RadioPrimitive.Item
            value={o.value}
            disabled={o.disabled}
            aria-describedby={o.disabled && o.disabledReason ? `${o.value}-reason` : undefined}
            className="group flex w-full min-w-0 flex-col overflow-hidden rounded-lg border border-border bg-surface text-left outline-none transition-colors duration-150 hover:border-border-strong focus-visible:ring-2 focus-visible:ring-ring/50 data-[state=checked]:border-accent data-[state=checked]:ring-1 data-[state=checked]:ring-accent disabled:cursor-not-allowed disabled:border-dashed disabled:bg-transparent disabled:hover:border-border max-sm:min-h-12"
          >
            {o.thumbnail ? <span className="block aspect-video w-full overflow-hidden bg-elevated">{o.thumbnail}</span> : null}
            <span className="flex flex-col gap-0.5 p-3">
              <span className="text-sm font-medium text-foreground group-disabled:text-muted-foreground">{o.title}</span>
              {o.description ? <span className="text-xs leading-5 text-muted-foreground">{o.description}</span> : null}
              {o.disabled && o.disabledReason ? (
                <span id={`${o.value}-reason`} className="mt-1 text-xs leading-5 text-warning">{o.disabledReason}</span>
              ) : null}
            </span>
          </RadioPrimitive.Item>
        </div>
      ))}
    </RadioPrimitive.Root>
  );
}
