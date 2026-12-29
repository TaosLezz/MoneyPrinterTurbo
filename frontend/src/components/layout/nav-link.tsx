"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils/cn";
import { useT } from "@/i18n";
import { usePreferences } from "@/stores/preferences";
import { shellMessages } from "./messages";
import { navLabel, type NavItem } from "./nav";
import { Playhead } from "./playhead";

export function isActivePath(pathname: string, href: string) {
  if (href === "/") return pathname === "/" || pathname.startsWith("/create/");
  return pathname === href || pathname.startsWith(`${href}/`);
}

/**
 * One navigation entry. In collapsed mode the label becomes the accessible name
 * and a tooltip (the caller wraps it).
 */
export function NavLink({
  item,
  collapsed = false,
  badge,
  onNavigate,
}: {
  item: NavItem;
  collapsed?: boolean;
  badge?: number;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  const active = isActivePath(pathname, item.href);
  const Icon = item.icon;
  const t = useT(shellMessages);
  const label = navLabel(item, usePreferences((state) => state.locale));
  const waiting = badge && badge > 0 ? t("waitingJobs", { count: badge }) : "";
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      aria-label={collapsed ? [label, waiting].filter(Boolean).join(", ") : undefined}
      onClick={onNavigate}
      className={cn(
        "relative flex h-9 items-center gap-3 rounded-md px-2.5 text-sm outline-none transition-colors max-md:h-11",
        "focus-visible:ring-2 focus-visible:ring-ring",
        active
          ? "bg-elevated text-foreground"
          : "text-muted-foreground hover:bg-elevated/60 hover:text-foreground",
        collapsed && "justify-center px-0",
      )}
    >
      <Playhead active={active} />
      <Icon aria-hidden className="size-4 shrink-0" />
      {collapsed ? null : <span className="truncate">{label}</span>}
      {waiting ? (
        <span
          title={waiting}
          className={cn(
            "ml-auto rounded-full bg-accent/15 px-1.5 font-mono text-[11px] tabular-nums text-accent",
            collapsed && "absolute right-1 top-0.5 ml-0 px-1 text-[10px]",
          )}
        >
          <span aria-hidden>{badge}</span>
          {collapsed ? null : <span className="sr-only">{waiting}</span>}
        </span>
      ) : null}
    </Link>
  );
}
