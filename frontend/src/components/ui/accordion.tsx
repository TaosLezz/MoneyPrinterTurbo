"use client";
import * as React from "react";
import { Accordion as AccordionPrimitive } from "radix-ui";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils/cn";

/** Disclosure for advanced options. Closed by default; the trigger names what it reveals, e.g. "Tùy chỉnh thêm". */
export function Disclosure({ title, description, children, defaultOpen = false, className }: { title: string; description?: string; children: React.ReactNode; defaultOpen?: boolean; className?: string }) {
  return (
    <AccordionPrimitive.Root type="single" collapsible defaultValue={defaultOpen ? "item" : undefined} className={cn("rounded-lg border border-border", className)}>
      <AccordionPrimitive.Item value="item" className="border-0">
        <AccordionPrimitive.Header>
          <AccordionPrimitive.Trigger className="group flex min-h-11 w-full items-center justify-between gap-3 rounded-lg px-4 py-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/50">
            <span className="flex min-w-0 flex-col">
              <span className="text-sm font-medium text-foreground">{title}</span>
              {description ? <span className="text-xs text-muted-foreground">{description}</span> : null}
            </span>
            <ChevronDown aria-hidden className="size-4 shrink-0 text-muted-foreground transition-transform duration-200 group-data-[state=open]:rotate-180 motion-reduce:transition-none" />
          </AccordionPrimitive.Trigger>
        </AccordionPrimitive.Header>
        <AccordionPrimitive.Content className="overflow-hidden">
          <div className="flex flex-col gap-4 border-t border-border px-4 py-4">{children}</div>
        </AccordionPrimitive.Content>
      </AccordionPrimitive.Item>
    </AccordionPrimitive.Root>
  );
}
