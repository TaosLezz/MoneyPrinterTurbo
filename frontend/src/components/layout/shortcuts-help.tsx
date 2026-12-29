"use client";

import Link from "next/link";
import { Dialog } from "radix-ui";
import { useEffect, useState } from "react";

import { useShortcut } from "@/hooks/use-shortcut";
import { useT } from "@/i18n";
import { shellMessages } from "./messages";

const SHORTCUTS = [
  { keys: "Ctrl/⌘ + K", label: "shortcutFind" },
  { keys: "Ctrl/⌘ + Enter", label: "shortcutStart" },
  { keys: "?", label: "shortcutHelp" },
  { keys: "Esc", label: "shortcutClose" },
] as const;

/** Shortcuts help. Opens with "?" outside text fields, or from the top bar. */
export function ShortcutsHelp() {
  const [open, setOpen] = useState(false);
  const t = useT(shellMessages);
  useShortcut("?", () => setOpen(true));
  useEffect(() => {
    const onOpen = () => setOpen(true);
    window.addEventListener("mpt:open-shortcuts", onOpen);
    return () => window.removeEventListener("mpt:open-shortcuts", onOpen);
  }, []);
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/60" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[min(420px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 rounded-xl border border-border bg-elevated p-5 shadow-popover outline-none">
          <Dialog.Title className="text-base font-semibold">{t("shortcutsTitle")}</Dialog.Title>
          <Dialog.Description className="mt-1 text-sm text-muted-foreground">
            {t("shortcutsNote")}
          </Dialog.Description>
          <dl className="mt-4 space-y-2">
            {SHORTCUTS.map((item) => (
              <div key={item.keys} className="flex items-center justify-between gap-4 text-sm">
                <dt className="text-muted-foreground">{t(item.label)}</dt>
                <dd><kbd className="rounded border border-border bg-background px-1.5 py-0.5 font-mono text-xs">{item.keys}</kbd></dd>
              </div>
            ))}
          </dl>
          <Link href="/?guide=1" onClick={() => setOpen(false)} className="mt-5 inline-block text-sm text-accent underline underline-offset-4">
            {t("guide")}
          </Link>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
