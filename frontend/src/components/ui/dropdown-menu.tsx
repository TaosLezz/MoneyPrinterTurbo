"use client";
import * as React from "react";
import { DropdownMenu as DropdownPrimitive } from "radix-ui";
import { cn } from "@/lib/utils/cn";

export const DropdownMenu = DropdownPrimitive.Root;
export const DropdownMenuTrigger = DropdownPrimitive.Trigger;

export function DropdownMenuContent({ children, align = "end", className }: { children: React.ReactNode; align?: "start" | "center" | "end"; className?: string }) {
  return (
    <DropdownPrimitive.Portal>
      <DropdownPrimitive.Content
        align={align}
        sideOffset={6}
        className={cn("z-(--z-dropdown) min-w-44 rounded-lg border border-border bg-elevated p-1 shadow-popover data-[state=open]:animate-in data-[state=open]:fade-in-0 duration-150", className)}
      >
        {children}
      </DropdownPrimitive.Content>
    </DropdownPrimitive.Portal>
  );
}

export function DropdownMenuItem({ children, icon, destructive, onSelect, disabled }: { children: React.ReactNode; icon?: React.ReactNode; destructive?: boolean; onSelect?: () => void; disabled?: boolean }) {
  return (
    <DropdownPrimitive.Item
      onSelect={onSelect}
      disabled={disabled}
      className={cn(
        "flex cursor-default items-center gap-2 rounded-sm px-2 py-2 text-sm outline-none data-[highlighted]:bg-surface data-[disabled]:opacity-50 max-sm:py-2.5",
        destructive ? "text-danger" : "text-foreground",
      )}
    >
      {icon}
      {children}
    </DropdownPrimitive.Item>
  );
}

export function DropdownMenuSeparator() {
  return <DropdownPrimitive.Separator className="my-1 h-px bg-border" />;
}
