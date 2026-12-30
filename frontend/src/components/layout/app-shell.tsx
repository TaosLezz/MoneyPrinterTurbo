"use client";

import { usePathname } from "next/navigation";
import { Suspense, type ReactNode } from "react";

import { Tour } from "../tour";
import { CommandPalette } from "./command-palette";
import { BackendBanner } from "./backend-banner";
import { ShortcutsHelp } from "./shortcuts-help";
import { Sidebar } from "./sidebar";
import { TopBar } from "./topbar";
import { useT } from "@/i18n";
import { cn } from "@/lib/utils/cn";
import { usePreferences } from "@/stores/preferences";
import { shellMessages } from "./messages";
import { titleForPath } from "./nav";

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const locale = usePreferences((state) => state.locale);
  const collapsed = usePreferences((state) => state.sidebarCollapsed);
  const t = useT(shellMessages);
  return (
    // The width of the sidebar, for bars that are fixed to the window (see create-frame).
    <div className={cn("flex min-h-dvh bg-background text-foreground", collapsed ? "[--sidebar-width:4rem]" : "[--sidebar-width:15rem]")}>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[60] focus:rounded-md focus:bg-elevated focus:px-3 focus:py-2 focus:text-sm focus:shadow-popover"
      >
        {t("skip")}
      </a>
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar title={titleForPath(pathname, locale)} />
        <BackendBanner />
        <main id="main" tabIndex={-1} className="flex min-w-0 flex-1 flex-col outline-none">
          {children}
        </main>
      </div>
      <CommandPalette />
      <ShortcutsHelp />
      <Suspense><Tour /></Suspense>
      {/* The desktop window removes its loading screen when this element exists (desktop/ui/startup.js). */}
      <span id="mpt-desktop-ready" hidden />
    </div>
  );
}
