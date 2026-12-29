"use client";
import * as React from "react";
import { Command } from "cmdk";
import { Dialog, DialogContent } from "./dialog";

export type CommandItem = { id: string; label: string; group: string; keywords?: string; shortcut?: React.ReactNode; onSelect: () => void };

/** Command palette shell (Ctrl/⌘ K opens it from the app shell). Filtering ignores diacritics. */
export function CommandMenu({ open, onOpenChange, items, title, placeholder, emptyLabel }: { open: boolean; onOpenChange: (o: boolean) => void; items: CommandItem[]; title: string; placeholder: string; emptyLabel: string }) {
  const groups = Array.from(new Set(items.map((i) => i.group)));
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={title} className="max-w-xl p-0">
        <Command label={title} className="flex flex-col" filter={(value, search, keywords) => {
          const hay = `${value} ${(keywords ?? []).join(" ")}`.normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/gi, "d").toLowerCase();
          const q = search.normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/gi, "d").toLowerCase().trim();
          return q.split(/\s+/).every((w) => hay.includes(w)) ? 1 : 0;
        }}>
          <Command.Input placeholder={placeholder} className="h-11 w-full border-b border-border bg-transparent px-4 text-sm outline-none placeholder:text-muted-foreground" />
          <Command.List className="max-h-80 overflow-y-auto p-2">
            <Command.Empty className="px-2 py-6 text-center text-sm text-muted-foreground">{emptyLabel}</Command.Empty>
            {groups.map((g) => (
              <Command.Group key={g} heading={g} className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:text-muted-foreground">
                {items.filter((i) => i.group === g).map((i) => (
                  <Command.Item key={i.id} value={i.label} keywords={i.keywords ? [i.keywords] : undefined} onSelect={() => { i.onSelect(); onOpenChange(false); }} className="flex min-h-9 cursor-default items-center justify-between gap-2 rounded-sm px-2 text-sm text-foreground data-[selected=true]:bg-surface">
                    {i.label}
                    {i.shortcut}
                  </Command.Item>
                ))}
              </Command.Group>
            ))}
          </Command.List>
        </Command>
      </DialogContent>
    </Dialog>
  );
}
