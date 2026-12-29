"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils/cn";
import type { NavItem } from "./nav";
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
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      aria-label={collapsed ? item.label : undefined}
      onClick={onNavigate}
      className={cn(
        "relative flex h-9 items-center gap-3 rounded-md px-2.5 text-sm outline-none transition-colors",
        "focus-visible:ring-2 focus-visible:ring-ring",
        active
          ? "bg-elevated text-foreground"
          : "text-muted-foreground hover:bg-elevated/60 hover:text-foreground",
        collapsed && "justify-center px-0",
      )}
    >
      <Playhead active={active} />
      <Icon aria-hidden className="size-4 shrink-0" />
      {collapsed ? null : <span className="truncate">{item.label}</span>}
      {badge && badge > 0 ? (
        <span
          aria-label={`${badge} việc đang chờ`}
          className={cn(
            "ml-auto rounded-full bg-accent/15 px-1.5 font-mono text-[11px] tabular-nums text-accent",
            collapsed && "absolute right-1 top-0.5 ml-0 px-1 text-[10px]",
          )}
        >
          {badge}
        </span>
      ) : null}
    </Link>
  );
}
