"use client";

import * as React from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { Page, PageWorkspace } from "@/components/layout/page";
import { ErrorState, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui";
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
        <Tabs value={mode} onValueChange={(v) => setMode(parseMode(v))}>
          <TabsList aria-label={t("modeLabel")}>
            <TabsTrigger value="film">{t("modeFilm")}</TabsTrigger>
            <TabsTrigger value="scene3d">{t("modeScene3d")}</TabsTrigger>
            <TabsTrigger value="duel">{t("modeDuel")}</TabsTrigger>
          </TabsList>
          <TabsContent value="film" className="mt-6"><FilmMode /></TabsContent>
          <TabsContent value="scene3d" className="mt-6"><Scene3DMode /></TabsContent>
          <TabsContent value="duel" className="mt-6"><DuelMode /></TabsContent>
        </Tabs>
        {options.isError ? (
          <ErrorState title={t("optionsError")} cause={errorText(options.error, t("genericError"))} onRetry={() => options.refetch()} />
        ) : null}
      </Page>
    </PageWorkspace>
  );
}
