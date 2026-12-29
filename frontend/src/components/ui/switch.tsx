"use client";
import * as React from "react";
import { Switch as SwitchPrimitive } from "radix-ui";
import { cn } from "@/lib/utils/cn";

export function Switch({ className, ...props }: React.ComponentProps<typeof SwitchPrimitive.Root>) {
  return (
    <SwitchPrimitive.Root
      className={cn(
        "relative inline-flex h-5 w-9 shrink-0 cursor-pointer items-center rounded-full border border-input-border bg-surface transition-colors duration-150 outline-none focus-visible:ring-2 focus-visible:ring-ring/40 data-[state=checked]:border-accent data-[state=checked]:bg-accent-strong disabled:cursor-not-allowed disabled:opacity-50 max-sm:h-6 max-sm:w-11",
        className,
      )}
      {...props}
    >
      <SwitchPrimitive.Thumb className="pointer-events-none block size-3.5 translate-x-0.5 rounded-full bg-foreground shadow-sm transition-transform duration-150 data-[state=checked]:translate-x-[18px] data-[state=checked]:bg-accent-foreground max-sm:size-4.5 max-sm:data-[state=checked]:translate-x-[22px]" />
    </SwitchPrimitive.Root>
  );
}
