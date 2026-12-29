"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { CircleArrowUp, HardDrive } from "lucide-react";
import type { ReactElement } from "react";

import { Tooltip } from "@/components/ui/tooltip";
import { useT } from "@/i18n";
import { studioFetch } from "@/lib/api/http";
import type { components } from "@/lib/api/schema";
import { cn } from "@/lib/utils/cn";
import { shellMessages } from "./messages";

type Notices = components["schemas"]["Notices"];

/**
 * Quiet lines above the settings link: a disk that is nearly full, a newer release.
 * Nothing is shown while there is nothing to say, or when the server does not answer.
 */
export function ShellNotices({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const t = useT(shellMessages);
  const notices = useQuery({
    queryKey: ["system", "notices"],
    queryFn: ({ signal }) => studioFetch<Notices>("/api/v1/studio/system/notices", { signal }),
    refetchInterval: 60_000,
    staleTime: 30_000,
    retry: false,
  });
  const disk = notices.data?.low_disks.reduce<Notices["low_disks"][number] | null>(
    (least, item) => (least === null || item.free_gb < least.free_gb ? item : least),
    null,
  );
  const update = notices.data?.update;
  if (!disk && !update) return null;

  const row = cn(
    "flex h-9 items-center gap-3 rounded-md px-2.5 text-sm text-muted-foreground outline-none transition-colors hover:bg-hover hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring max-md:h-11",
    collapsed && "justify-center px-0",
  );
  return (
    <>
      {disk ? (
        <Named collapsed={collapsed} label={t("diskLow", { free: Math.floor(disk.free_gb) })} hint={t("diskLowHint")}>
          <Link href="/settings/studio" onClick={onNavigate} aria-label={t("diskLow", { free: Math.floor(disk.free_gb) })} className={row}>
            <HardDrive aria-hidden className="size-4 shrink-0 text-warning" />
            {collapsed ? null : <span className="truncate">{t("diskLow", { free: Math.floor(disk.free_gb) })}</span>}
          </Link>
        </Named>
      ) : null}
      {update ? (
        <Named collapsed={collapsed} label={t("update", { version: update.version })} hint={t("updateHint")}>
          <a href={update.url} target="_blank" rel="noopener noreferrer" aria-label={t("update", { version: update.version })} className={row}>
            <CircleArrowUp aria-hidden className="size-4 shrink-0 text-accent" />
            {collapsed ? null : <span className="truncate">{t("update", { version: update.version })}</span>}
          </a>
        </Named>
      ) : null}
    </>
  );
}

function Named({ collapsed, label, hint, children }: { collapsed: boolean; label: string; hint: string; children: ReactElement }) {
  return (
    <Tooltip content={collapsed ? `${label}. ${hint}` : hint} side="right">
      {children}
    </Tooltip>
  );
}
