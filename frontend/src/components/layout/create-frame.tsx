"use client";

import Link from "next/link";
import { useId, useRef, type ReactNode } from "react";

import { Page } from "@/components/layout/page";
import { useT } from "@/i18n";
import { cn } from "@/lib/utils/cn";
import { shellMessages } from "./messages";

export type MissingItem = {
  id: string;
  text: string;
  /** Settings or another page that fixes it. */
  href?: string;
  /** Moves to the field on this page that fixes it. */
  onSelect?: () => void;
};

/**
 * What will be made, what is still missing, and the one main action of a create screen.
 * `CreateFrame` places it; an editor with its own panes can use it alone.
 */
export function CreateSummary({
  made,
  missing,
  consent,
  action,
  note,
  className,
}: {
  /** Short lines in people words: length, voice, style. */
  made: ReactNode[];
  missing: MissingItem[];
  /** Consent for paid or external work. It stands directly above the button. */
  consent?: ReactNode;
  /** The one primary button. */
  action: ReactNode;
  note?: ReactNode;
  className?: string;
}) {
  const t = useT(shellMessages);
  const headingId = useId();
  const missingRef = useRef<HTMLDivElement>(null);
  return (
    <section aria-labelledby={headingId} className={cn("flex flex-col gap-5", className)}>
      <div className="flex flex-col gap-2">
        <h2 id={headingId} className="text-sm font-medium">{t("willMake")}</h2>
        <ul className="flex flex-col gap-1.5 text-sm text-muted-foreground">
          {made.map((line, index) => <li key={index}>{line}</li>)}
        </ul>
      </div>
      {missing.length > 0 ? (
        <div ref={missingRef} className="flex scroll-mt-20 flex-col gap-2 border-t border-border pt-4 text-sm">
          <h3 className="text-muted-foreground">{t("stillMissing")}</h3>
          <ul className="flex flex-col gap-1.5">
            {missing.map((item) => (
              <li key={item.id} className="flex items-start gap-2">
                <span aria-hidden className="mt-2 size-1.5 shrink-0 rounded-full bg-warning" />
                {item.onSelect ? (
                  <button type="button" onClick={item.onSelect} className="text-left underline-offset-4 hover:underline">{item.text}</button>
                ) : (
                  <span>
                    {item.text}
                    {item.href ? <> <Link href={item.href} className="whitespace-nowrap text-accent underline-offset-4 hover:underline">{t("openSettings")}</Link></> : null}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {consent ? <div className="border-t border-border pt-4 text-sm text-secondary-foreground">{consent}</div> : null}
      <div className="max-lg:fixed max-lg:inset-x-0 max-lg:bottom-0 max-lg:z-20 max-lg:border-t max-lg:border-border max-lg:bg-background/95 max-lg:px-4 max-lg:pb-[max(0.75rem,env(safe-area-inset-bottom))] max-lg:pt-3 max-lg:backdrop-blur md:max-lg:left-[var(--sidebar-width)] [&_button]:w-full">
        {missing.length > 0 ? (
          <p className="mb-2 text-xs text-muted-foreground lg:hidden">
            <a
              href={`#${headingId}`}
              onClick={(event) => {
                event.preventDefault();
                missingRef.current?.scrollIntoView({ block: "center" });
              }}
              className="underline-offset-4 hover:underline"
            >
              {t("missingCount", { count: missing.length })}
            </a>
          </p>
        ) : null}
        {action}
      </div>
      {note ? <p className="text-xs text-muted-foreground">{note}</p> : null}
    </section>
  );
}

/**
 * The frame of every create screen: the choices on the left, the summary with the main button on the right.
 * Below 1024 px the summary follows the choices and the button stays at the bottom of the window.
 */
export function CreateFrame({
  intro,
  alerts,
  children,
  ...summary
}: {
  intro?: ReactNode;
  /** Messages above both columns: draft restored, start failed. */
  alerts?: ReactNode;
  children: ReactNode;
} & Omit<Parameters<typeof CreateSummary>[0], "className">) {
  return (
    <Page width="wide" intro={intro} className="max-w-[1120px] max-lg:pb-36">
      {alerts}
      <div className="grid gap-x-12 gap-y-8 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0">{children}</div>
        <aside className="border-border max-lg:border-t max-lg:pt-6 lg:sticky lg:top-20 lg:self-start lg:border-l lg:pl-8">
          <CreateSummary {...summary} />
        </aside>
      </div>
    </Page>
  );
}
