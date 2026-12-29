"use client";

import { Command } from "cmdk";
import { Dialog } from "radix-ui";
import { useRouter } from "next/navigation";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

import { useShortcut } from "@/hooks/use-shortcut";
import { pick, useT } from "@/i18n";
import { shellMessages } from "./messages";
import { useProjectsRecent } from "@/hooks/use-recent-projects";
import { cn } from "@/lib/utils/cn";
import { usePreferences } from "@/stores/preferences";
import { CREATE_MODES, EXPLORE_NAV, navLabel, PRIMARY_NAV, SETTINGS_NAV } from "./nav";

/** Ctrl/Cmd+K: go to a page, a create mode, a recent project, or toggle the theme. */
export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const router = useRouter();
  const { resolvedTheme, setTheme } = useTheme();
  const recent = useProjectsRecent();
  const t = useT(shellMessages);
  const locale = usePreferences((state) => state.locale);

  useShortcut("mod+k", () => setOpen((value) => !value), { allowInInput: true });

  useEffect(() => {
    const onOpen = () => setOpen(true);
    window.addEventListener("mpt:open-command-palette", onOpen);
    return () => window.removeEventListener("mpt:open-command-palette", onOpen);
  }, []);

  const go = (href: string) => {
    setOpen(false);
    router.push(href);
  };

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/60" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed left-1/2 top-[12vh] z-50 w-[min(640px,calc(100vw-2rem))] -translate-x-1/2 overflow-hidden rounded-xl border border-border bg-elevated shadow-popover outline-none"
        >
          <Dialog.Title className="sr-only">{t("paletteTitle")}</Dialog.Title>
          <Command label={t("paletteTitle")} loop className="flex flex-col">
            <Command.Input
              placeholder={t("palettePlaceholder")}
              className="h-12 w-full border-b border-border bg-transparent px-4 text-sm outline-none placeholder:text-muted-foreground"
            />
            <Command.List className="max-h-[60vh] overflow-y-auto p-2">
              <Command.Empty className="px-3 py-6 text-center text-sm text-muted-foreground">{t("paletteEmpty")}</Command.Empty>
              <Command.Group heading={t("pages")} className="text-xs text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                {[...PRIMARY_NAV, ...EXPLORE_NAV, SETTINGS_NAV].map((item) => (
                  <Item key={item.href} value={`${t("keywordPage")} ${item.label} ${item.en}`} onSelect={() => go(item.href)}>
                    <item.icon aria-hidden className="size-4" />
                    {navLabel(item, locale)}
                  </Item>
                ))}
              </Command.Group>
              <Command.Group heading={t("createModes")} className="text-xs text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                {CREATE_MODES.map((mode) => (
                  <Item key={mode.href} value={`${t("keywordCreate")} ${mode.label} ${mode.en} ${mode.hint} ${mode.hintEn}`} onSelect={() => go(mode.href)}>
                    {navLabel(mode, locale)}
                    <span className="ml-auto truncate text-xs text-muted-foreground max-sm:hidden">{pick(mode.hint, mode.hintEn, locale)}</span>
                  </Item>
                ))}
              </Command.Group>
              {recent.length > 0 ? (
                <Command.Group heading={t("recentProjects")} className="text-xs text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                  {recent.map((project) => (
                    <Item key={project.id} value={`${t("keywordProject")} ${project.name}`} onSelect={() => go(`/projects/${project.id}`)}>
                      {project.name}
                    </Item>
                  ))}
                </Command.Group>
              ) : null}
              <Command.Group heading={t("theme")} className="text-xs text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                <Item
                  value={t("keywordTheme")}
                  onSelect={() => {
                    setTheme(resolvedTheme === "dark" ? "light" : "dark");
                    setOpen(false);
                  }}
                >
                  {t(resolvedTheme === "dark" ? "switchToLight" : "switchToDark")}
                </Item>
              </Command.Group>
              <Command.Group heading={t("help")} className="text-xs text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                <Item value={t("guide")} onSelect={() => go("/?guide=1")}>{t("guide")}</Item>
              </Command.Group>
            </Command.List>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function Item({ value, onSelect, children }: { value: string; onSelect: () => void; children: React.ReactNode }) {
  return (
    <Command.Item
      value={value}
      onSelect={onSelect}
      className={cn(
        "flex cursor-pointer items-center gap-3 rounded-md px-2.5 py-2 text-sm text-foreground",
        "data-[selected=true]:bg-background data-[selected=true]:text-foreground",
      )}
    >
      {children}
    </Command.Item>
  );
}
