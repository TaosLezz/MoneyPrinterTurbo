"use client";

import * as React from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { Page, PageWorkspace } from "@/components/layout/page";
import { ErrorState, SegmentedControl } from "@/components/ui";
import { useT } from "@/i18n";
import { errorText } from "./logic";
import { useAnimeOptions } from "./api";
import { DuelMode } from "./duel";
import { FilmMode } from "./film";
import { messages } from "./messages";
import { Scene3DMode } from "./scene3d";

export type AnimeMode = "film" | "scene3d" | "duel";
const MODES: AnimeMode[] = ["film", "scene3d", "duel"];

/** The mode lives in the URL (`?mode=scene3d`), so a link or a reload opens the same kind of film. */
export function parseMode(value: string | null): AnimeMode {
  return MODES.includes(value as AnimeMode) ? (value as AnimeMode) : "film";
}

export function AnimePage() {
  const t = useT(messages);
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const mode = parseMode(params.get("mode"));
  const options = useAnimeOptions();

  function setMode(next: AnimeMode) {
    const query = new URLSearchParams(params.toString());
    if (next === "film") query.delete("mode");
    else query.set("mode", next);
    const text = query.toString();
    router.replace(text ? `${pathname}?${text}` : pathname, { scroll: false });
  }

  const intro = { film: t("introFilm"), scene3d: t("introScene3d"), duel: t("introDuel") }[mode];

  return (
    <PageWorkspace>
      <Page width="wide" intro={mode === "film" ? undefined : intro} className="pb-24">
        <div className="mb-8 flex flex-col gap-3">
          <SegmentedControl
            label={t("modeLabel")}
            value={mode}
            onValueChange={(v) => setMode(parseMode(v))}
            options={[
              { value: "film", label: t("modeFilm") },
              { value: "scene3d", label: t("modeScene3d") },
              { value: "duel", label: t("modeDuel") },
            ]}
          />
        </div>
        {mode === "film" ? <FilmMode /> : null}
        {mode === "scene3d" ? <Scene3DMode /> : null}
        {mode === "duel" ? <DuelMode /> : null}
        {options.isError ? (
          <ErrorState title={t("optionsError")} cause={errorText(options.error, t("genericError"))} onRetry={() => options.refetch()} />
        ) : null}
      </Page>
    </PageWorkspace>
  );
}
