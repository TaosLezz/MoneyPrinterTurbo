"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { CommandPalette } from "./command-palette";
import { BackendBanner } from "./backend-banner";
import { ShortcutsHelp } from "./shortcuts-help";
import { Sidebar } from "./sidebar";
import { TopBar } from "./topbar";
import { titleForPath } from "./nav";

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  return (
    <div className="flex min-h-dvh bg-background text-foreground">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[60] focus:rounded-md focus:bg-elevated focus:px-3 focus:py-2 focus:text-sm focus:shadow-popover"
      >
        Chuyển đến nội dung chính
      </a>
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar title={titleForPath(pathname)} />
        <BackendBanner />
        <main id="main" tabIndex={-1} className="flex min-w-0 flex-1 flex-col outline-none">
          {children}
        </main>
      </div>
      <CommandPalette />
      <ShortcutsHelp />
    </div>
  );
}
