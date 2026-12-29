"use client";

import Link from "next/link";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";

import { IconButton } from "@/components/ui/icon-button";
import { Tooltip } from "@/components/ui/tooltip";
import { useActiveJobs } from "@/hooks/use-jobs-summary";
import { usePreferences } from "@/stores/preferences";
import { useT } from "@/i18n";
import { cn } from "@/lib/utils/cn";
import { shellMessages } from "./messages";
import { EXPLORE_NAV, navLabel, PRIMARY_NAV, SETTINGS_NAV } from "./nav";
import { NavLink } from "./nav-link";
import { ShellNotices } from "./shell-notices";

export function Sidebar() {
  const collapsed = usePreferences((state) => state.sidebarCollapsed);
  const setCollapsed = usePreferences((state) => state.setSidebarCollapsed);
  const locale = usePreferences((state) => state.locale);
  const t = useT(shellMessages);
  const activeJobs = useActiveJobs();
  const queueCount = activeJobs.data?.length ?? 0;

  return (
    <aside
      data-collapsed={collapsed}
      className={cn(
        "sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-border bg-sidebar transition-[width] duration-200 md:flex",
        collapsed ? "w-16" : "w-60",
      )}
    >
      <div className={cn("flex h-14 items-center gap-2 px-3", collapsed && "justify-center px-0")}>
        <Link href="/" aria-label={t("home")} className="flex items-center gap-2 rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring">
          <BrandMark />
          {collapsed ? null : <span className="text-sm font-semibold tracking-tight">MoneyPrinter</span>}
        </Link>
      </div>
      <nav aria-label={t("mainNav")} className="flex flex-1 flex-col gap-0.5 overflow-y-auto px-2 py-2">
        {PRIMARY_NAV.map((item) => (
          <Collapsible key={item.href} collapsed={collapsed} label={navLabel(item, locale)}>
            <NavLink
              item={item}
              collapsed={collapsed}
              badge={item.badge === "queue" ? queueCount : undefined}
            />
          </Collapsible>
        ))}
        {collapsed ? null : (
          <p className="mt-4 px-2.5 pb-1 text-xs font-medium text-muted-foreground">{t("explore")}</p>
        )}
        {collapsed ? <hr className="my-2 border-border" /> : null}
        {EXPLORE_NAV.map((item) => (
          <Collapsible key={item.href} collapsed={collapsed} label={navLabel(item, locale)}>
            <NavLink item={item} collapsed={collapsed} />
          </Collapsible>
        ))}
      </nav>
      <div className="flex flex-col gap-0.5 border-t border-border px-2 py-2">
        <ShellNotices collapsed={collapsed} />
        <Collapsible collapsed={collapsed} label={navLabel(SETTINGS_NAV, locale)}>
          <NavLink item={SETTINGS_NAV} collapsed={collapsed} />
        </Collapsible>
        <div className={cn("flex", collapsed ? "justify-center" : "justify-end")}>
          <IconButton
            label={t(collapsed ? "expand" : "collapse")}
            onClick={() => setCollapsed(!collapsed)}
            aria-expanded={!collapsed}
          >
            {collapsed ? <PanelLeftOpen aria-hidden className="size-4" /> : <PanelLeftClose aria-hidden className="size-4" />}
          </IconButton>
        </div>
      </div>
    </aside>
  );
}

function Collapsible({ collapsed, label, children }: { collapsed: boolean; label: string; children: React.ReactNode }) {
  if (!collapsed) return <>{children}</>;
  return (
    <Tooltip content={label} side="right">
      <div className="relative">{children}</div>
    </Tooltip>
  );
}

/** Brand mark: a playhead over a frame. Own design, no stock image. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={cn("size-6 shrink-0", className)}>
      <rect x="2" y="3" width="20" height="18" rx="3" className="fill-elevated stroke-border" strokeWidth="1" />
      <path d="M12 3v18" className="stroke-accent" strokeWidth="2" />
      <path d="M9.5 3h5v2.5h-5z" className="fill-accent" />
      <path d="M6 15.5h4" className="stroke-muted-foreground" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}
