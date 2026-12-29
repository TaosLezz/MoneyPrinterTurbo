"use client";
import * as React from "react";
import { Checkbox as CheckboxPrimitive } from "radix-ui";
import { Check, Minus } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export function Checkbox({ className, ...props }: React.ComponentProps<typeof CheckboxPrimitive.Root>) {
  return (
    <CheckboxPrimitive.Root
      className={cn(
        "peer inline-flex size-4 shrink-0 items-center justify-center rounded-xs border border-input-border bg-surface outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring/40 data-[state=checked]:border-accent data-[state=checked]:bg-accent-strong data-[state=indeterminate]:border-accent data-[state=indeterminate]:bg-accent-strong disabled:cursor-not-allowed disabled:opacity-50 max-sm:size-5",
        className,
      )}
      {...props}
    >
      <CheckboxPrimitive.Indicator className="text-accent-foreground">
        {props.checked === "indeterminate" ? <Minus className="size-3.5" aria-hidden /> : <Check className="size-3.5" aria-hidden />}
      </CheckboxPrimitive.Indicator>
    </CheckboxPrimitive.Root>
  );
}
