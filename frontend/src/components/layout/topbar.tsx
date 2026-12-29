"use client";

import { DropdownMenu, Dialog } from "radix-ui";
import { Keyboard, Languages, Menu, Monitor, Moon, Search, Sun, X } from "lucide-react";
import { useTheme } from "next-themes";
import { useState, type ReactNode } from "react";

import { useHasMounted } from "@/hooks/use-has-mounted";
import { useT } from "@/i18n";
import { shellMessages } from "./messages";

import { IconButton } from "@/components/ui/icon-button";
import { usePreferences } from "@/stores/preferences";
import type { Locale } from "@/i18n";
import { EXPLORE_NAV, PRIMARY_NAV, SETTINGS_NAV } from "./nav";
import { NavLink } from "./nav-link";
import { JobsIndicator } from "./jobs-indicator";
import { ShellNotices } from "./shell-notices";
import { BrandMark } from "./sidebar";

const LOCALE_OPTIONS: { value: Locale; label: string }[] = [
  { value: "vi", label: "Tiếng Việt" },
  { value: "en", label: "English" },
];

const openPalette = () => window.dispatchEvent(new Event("mpt:open-command-palette"));

export function TopBar({ title }: { title: string }) {
  const t = useT(shellMessages);
  const mounted = useHasMounted();
  const apple = mounted && /Mac|iPhone|iPad/.test(navigator.platform);
  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-2 border-b border-border bg-background/95 px-3 backdrop-blur supports-[backdrop-filter]:bg-background/80 md:px-5">
      <MobileNav />
      <h1 className="min-w-0 flex-1 truncate text-sm font-semibold md:text-base">{title}</h1>
      <button
        type="button"
        title={t("findCommand")}
        onClick={openPalette}
        className="hidden h-8 w-64 items-center gap-2 whitespace-nowrap rounded-md border border-border bg-surface px-2.5 text-sm text-muted-foreground outline-none transition-colors hover:border-border-strong hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring lg:flex"
      >
        <Search aria-hidden className="size-4" />
        <span className="truncate">{t("find")}</span>
        <kbd aria-hidden className="ml-auto shrink-0 font-mono text-xs">{apple ? "⌘K" : "Ctrl K"}</kbd>
      </button>
      <IconButton label={t("findCommand")} onClick={openPalette} className="lg:hidden">
        <Search aria-hidden className="size-4" />
      </IconButton>
      <JobsIndicator />
      <IconButton
        label={t("shortcuts")}
        onClick={() => window.dispatchEvent(new Event("mpt:open-shortcuts"))}
        className="hidden sm:inline-flex"
      >
        <Keyboard aria-hidden className="size-4" />
      </IconButton>
      <ThemeLocaleMenu />
    </header>
  );
}

export function ThemeLocaleMenu() {
  const t = useT(shellMessages);
  const { theme, setTheme } = useTheme();
  const locale = usePreferences((state) => state.locale);
  const setLocale = usePreferences((state) => state.setLocale);
  const mounted = useHasMounted();
  // The saved theme is only known after hydration; the server renders the default icon.
  const shown = mounted ? theme : "dark";
  const ThemeIcon = shown === "light" ? Sun : shown === "system" ? Monitor : Moon;
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <IconButton label={t("themeLocale")}>
          <ThemeIcon aria-hidden className="size-4" />
        </IconButton>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={8} className="z-50 w-52 rounded-lg border border-border bg-elevated p-1 shadow-popover">
          <DropdownMenu.Label className="px-2 py-1.5 text-xs text-muted-foreground">{t("theme")}</DropdownMenu.Label>
          <DropdownMenu.RadioGroup value={shown ?? "dark"} onValueChange={setTheme}>
            <MenuRadio value="dark" icon={<Moon className="size-4" aria-hidden />}>{t("dark")}</MenuRadio>
            <MenuRadio value="light" icon={<Sun className="size-4" aria-hidden />}>{t("light")}</MenuRadio>
            <MenuRadio value="system" icon={<Monitor className="size-4" aria-hidden />}>{t("system")}</MenuRadio>
          </DropdownMenu.RadioGroup>
          <DropdownMenu.Separator className="my-1 h-px bg-border" />
          <DropdownMenu.Label className="px-2 py-1.5 text-xs text-muted-foreground">{t("language")}</DropdownMenu.Label>
          <DropdownMenu.RadioGroup value={locale} onValueChange={(value) => setLocale(value as Locale)}>
            {LOCALE_OPTIONS.map((option) => (
              <MenuRadio key={option.value} value={option.value} icon={<Languages className="size-4" aria-hidden />}>
                {option.label}
              </MenuRadio>
            ))}
          </DropdownMenu.RadioGroup>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

function MenuRadio({ value, icon, children }: { value: string; icon: ReactNode; children: ReactNode }) {
  return (
    <DropdownMenu.RadioItem
      value={value}
      className="flex cursor-pointer items-center gap-2.5 rounded-md px-2 py-1.5 text-sm outline-none data-[highlighted]:bg-background"
    >
      {icon}
      {children}
    </DropdownMenu.RadioItem>
  );
}

/** Below md the sidebar is a sheet opened from the top bar. */
export function MobileNav() {
  const t = useT(shellMessages);
  const [open, setOpen] = useState(false);
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <IconButton label={t("openMenu")} className="md:hidden">
          <Menu aria-hidden className="size-5" />
        </IconButton>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/60" />
        <Dialog.Content className="fixed inset-y-0 left-0 z-50 flex w-72 max-w-[85vw] flex-col border-r border-border bg-sidebar p-3 shadow-popover outline-none">
          <div className="mb-2 flex h-10 items-center justify-between">
            <span className="flex items-center gap-2 text-sm font-semibold">
              <BrandMark /> MoneyPrinter
            </span>
            <Dialog.Close asChild>
              <IconButton label={t("closeMenu")}>
                <X aria-hidden className="size-4" />
              </IconButton>
            </Dialog.Close>
          </div>
          <Dialog.Title className="sr-only">{t("menu")}</Dialog.Title>
          <nav aria-label={t("mainNav")} className="flex flex-1 flex-col gap-0.5 overflow-y-auto">
            {PRIMARY_NAV.map((item) => (
              <NavLink key={item.href} item={item} onNavigate={() => setOpen(false)} />
            ))}
            <p className="mt-4 px-2.5 pb-1 text-xs font-medium text-muted-foreground">{t("explore")}</p>
            {EXPLORE_NAV.map((item) => (
              <NavLink key={item.href} item={item} onNavigate={() => setOpen(false)} />
            ))}
            <div className="mt-auto border-t border-border pt-2">
              <ShellNotices onNavigate={() => setOpen(false)} />
              <NavLink item={SETTINGS_NAV} onNavigate={() => setOpen(false)} />
            </div>
          </nav>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
