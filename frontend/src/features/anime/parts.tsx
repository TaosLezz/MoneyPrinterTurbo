"use client";

import * as React from "react";

import { Skeleton } from "@/components/ui";
import { useT } from "@/i18n";

import { messages } from "./messages";

/** The plain state word of a run, in the screen language. */
export function useStateText(): (state: string) => string {
  const t = useT(messages);
  return (state: string) => {
    switch (state) {
      case "done": return t("stateDone");
      case "running": return t("stateRunning");
      case "queued": return t("stateQueued");
      case "failed": return t("stateFailed");
      case "cancelled": return t("stateCancelled");
      case "interrupted": return t("stateInterrupted");
      default: return "";
    }
  };
}

/** Day, month and time of a run, from the epoch seconds the server gives: 30/12 00:16. */
export function whenText(epochSeconds: number | null | undefined): string {
  if (!epochSeconds) return "";
  const at = new Date(epochSeconds * 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(at.getDate())}/${pad(at.getMonth() + 1)} ${pad(at.getHours())}:${pad(at.getMinutes())}`;
}

export function useWhen(): (epochSeconds: number | null | undefined) => string {
  return whenText;
}

/** The percentage of a measured progress fraction, or null when nothing is measured yet. */
export function percentOf(progress: number | null | undefined): number | null {
  if (progress === null || progress === undefined) return null;
  return Math.max(0, Math.min(100, Math.round(progress * 100)));
}

export function HistoryList({
  heading,
  emptyText,
  loading,
  items,
  onOpen,
}: {
  heading: string;
  emptyText: string;
  loading: boolean;
  items: { key: string; title: string; when: string; state: string }[] | undefined;
  onOpen: (key: string) => void;
}) {
  return (
    <section aria-labelledby="anime-history" className="flex flex-col gap-3 border-t border-border pt-6">
      <h3 id="anime-history" className="text-base font-medium text-foreground">{heading}</h3>
      {loading ? <Skeleton className="h-16 w-full" /> : null}
      {items && items.length === 0 ? <p className="text-sm text-muted-foreground">{emptyText}</p> : null}
      {items && items.length > 0 ? (
        <ul className="flex flex-col divide-y divide-border rounded-lg border border-border">
          {items.map((item) => (
            <li key={item.key}>
              <button
                type="button"
                className="flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left text-sm hover:bg-hover focus-visible:outline-2 focus-visible:outline-ring"
                onClick={() => onOpen(item.key)}
              >
                <span className="min-w-0 truncate">{item.title}</span>
                <span className="flex shrink-0 items-center gap-3 text-xs tabular-nums text-muted-foreground">
                  <span>{item.when}</span>
                  <span>{item.state}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
