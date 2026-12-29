"use client";
import * as React from "react";
import { RadioGroup as RadioPrimitive } from "radix-ui";
import { cn } from "@/lib/utils/cn";

export type SegmentOption = { value: string; label: string; disabled?: boolean };

/** Mutually exclusive options in one row. Arrow keys move and select (roving focus). */
export function SegmentedControl({
  label,
  value,
  onValueChange,
  options,
  name,
  disabled,
  size = "md",
  fullWidth = false,
  className,
}: {
  label: string;
  value: string;
  onValueChange: (value: string) => void;
  options: SegmentOption[];
  name?: string;
  disabled?: boolean;
  size?: "sm" | "md";
  /** Stretch to the column. Default hugs its options. */
  fullWidth?: boolean;
  className?: string;
}) {
  return (
    <RadioPrimitive.Root
      aria-label={label}
      name={name}
      value={value}
      disabled={disabled}
      onValueChange={onValueChange}
      className={cn("inline-flex max-w-full rounded-md border border-border bg-surface p-0.5", fullWidth && "flex w-full", className)}
    >
      {options.map((o) => (
        <RadioPrimitive.Item
          key={o.value}
          value={o.value}
          disabled={o.disabled}
          className={cn(
            "inline-flex min-h-8 items-center justify-center rounded-sm px-3 font-medium text-muted-foreground transition-colors duration-150 outline-none focus-visible:ring-2 focus-visible:ring-ring/50 data-[state=checked]:bg-elevated data-[state=checked]:text-foreground data-[state=checked]:shadow-sm disabled:cursor-not-allowed disabled:opacity-50 hover:text-foreground max-sm:min-h-10",
            size === "sm" ? "text-xs" : "text-sm",
            fullWidth && "flex-1",
          )}
        >
          {o.label}
        </RadioPrimitive.Item>
      ))}
    </RadioPrimitive.Root>
  );
}
