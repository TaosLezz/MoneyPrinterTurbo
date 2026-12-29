"use client";
import * as React from "react";
import { Slider as SliderPrimitive } from "radix-ui";
import { cn } from "@/lib/utils/cn";

export type SliderProps = {
  id?: string;
  label: string;
  value: number;
  onValueChange: (value: number) => void;
  min: number;
  max: number;
  step?: number;
  /** Display formatter for the value next to the label, mono. */
  format?: (value: number) => string;
  disabled?: boolean;
  className?: string;
};

export function Slider({ id, label, value, onValueChange, min, max, step = 1, format, disabled, className }: SliderProps) {
  const text = format ? format(value) : String(value);
  return (
    <div className={cn("flex flex-col gap-2", className)}>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="text-sm font-medium text-secondary-foreground">{label}</label>
        <output htmlFor={id} className="font-mono text-sm tabular-nums text-foreground">{text}</output>
      </div>
      <SliderPrimitive.Root
        id={id}
        value={[value]}
        min={min}
        max={max}
        step={step}
        disabled={disabled}
        onValueChange={(v) => onValueChange(v[0] ?? min)}
        aria-label={label}
        className="relative flex h-5 w-full touch-none items-center select-none data-[disabled]:opacity-50"
      >
        <SliderPrimitive.Track className="relative h-1.5 grow overflow-hidden rounded-full bg-border-strong">
          <SliderPrimitive.Range className="absolute h-full bg-accent" />
        </SliderPrimitive.Track>
        <SliderPrimitive.Thumb className="block size-4 rounded-full border border-accent bg-foreground shadow-sm outline-none transition-transform duration-150 focus-visible:ring-2 focus-visible:ring-ring/50 data-[disabled]:cursor-not-allowed" />
      </SliderPrimitive.Root>
    </div>
  );
}
