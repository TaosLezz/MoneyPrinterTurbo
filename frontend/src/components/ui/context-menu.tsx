"use client";
import * as React from "react";
import { ContextMenu as ContextPrimitive } from "radix-ui";
import { cn } from "@/lib/utils/cn";

export const ContextMenu = ContextPrimitive.Root;
export const ContextMenuTrigger = ContextPrimitive.Trigger;

export function ContextMenuContent({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <ContextPrimitive.Portal>
      <ContextPrimitive.Content className={cn("z-(--z-dropdown) min-w-44 rounded-lg border border-border bg-elevated p-1 shadow-popover data-[state=open]:animate-in data-[state=open]:fade-in-0 duration-150", className)}>
        {children}
      </ContextPrimitive.Content>
    </ContextPrimitive.Portal>
  );
}

export function ContextMenuItem({ children, icon, destructive, disabled, onSelect }: { children: React.ReactNode; icon?: React.ReactNode; destructive?: boolean; disabled?: boolean; onSelect?: () => void }) {
  return (
    <ContextPrimitive.Item
      disabled={disabled}
      onSelect={onSelect}
      className={cn("flex cursor-default items-center gap-2 rounded-sm px-2 py-2 text-sm outline-none data-[highlighted]:bg-surface data-[disabled]:opacity-50", destructive ? "text-danger" : "text-foreground")}
    >
      {icon}
      {children}
    </ContextPrimitive.Item>
  );
}
