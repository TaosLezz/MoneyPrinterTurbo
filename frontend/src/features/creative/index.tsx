"use client";

import { Suspense, useCallback } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { Page } from "@/components/layout/page";
import { Skeleton, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui";
import { useT } from "@/i18n";
import { BoardEditor } from "./scenes/editor";
import { BoardsList } from "./scenes/boards";
import { ModelsPanel } from "./models";
import { messages } from "./messages";
import { parseTab, type Tab } from "./logic";
import { TopicTab } from "./topic-tab";
import { ScriptPanel } from "./script-panel";
import type { EditResult } from "./scenes/api";

export function CreativePage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full" />}>
      <CreativeShell />
    </Suspense>
  );
}

/**
 * Three parts in one screen: the topic, the storyboards, the 3D models. The part and the
 * storyboard or film chosen are in the URL, so a reload or a shared link lands on the same view.
 */
function CreativeShell() {
  const t = useT(messages);
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const tab: Tab = parseTab(params.get("tab"));
  const board = params.get("board");
  const film = params.get("film");
  // `?script=<request>` opens that request's script above the form; `?topic=` fills the topic once.
  const script = params.get("script");
  const topic = params.get("topic");

  const update = useCallback(
    (next: Record<string, string | null>) => {
      const query = new URLSearchParams(params.toString());
      for (const [key, value] of Object.entries(next)) {
        if (value === null) query.delete(key);
        else query.set(key, value);
      }
      const text = query.toString();
      router.replace(text ? `${pathname}?${text}` : pathname, { scroll: false });
    },
    [params, pathname, router],
  );

  const changeTab = (value: string) => {
    // Leaving the storyboards drops the chosen storyboard and its build, so the next visit starts from the list.
    update({ tab: value, board: value === "scenes" ? board : null, film: value === "scenes" ? film : null });
  };

  const savedNew = (result: EditResult) => {
    update({ tab: "scenes", board: result.token, film: null });
  };

  return (
    <div className="flex min-w-0 flex-1 flex-col">
      {/* The topic part uses the create frame's box (1120 px, its own padding); the other parts keep the 1280 px editor width. */}
      <div className={`mx-auto flex w-full flex-col gap-4 pt-5 md:pt-6 ${tab === "topic" ? "max-w-[1120px]" : "max-w-[1280px] px-4 sm:px-6 lg:px-8"}`}>
        <Tabs value={tab} onValueChange={changeTab}>
          <TabsList aria-label={t("partsAria")} className={tab === "topic" ? "px-4 sm:px-6 lg:px-8" : undefined}>
            <TabsTrigger value="topic">{t("tabTopic")}</TabsTrigger>
            <TabsTrigger value="scenes">{t("tabScenes")}</TabsTrigger>
            <TabsTrigger value="models">{t("tabModels")}</TabsTrigger>
          </TabsList>

          <TabsContent value="topic" className="outline-none">
            {script ? (
              <div className="mb-10 flex flex-col gap-6">
                <ScriptPanel id={script} onClose={() => update({ script: null })} />
              </div>
            ) : null}
            <TopicTab presetTopic={topic} />
          </TabsContent>

          <TabsContent value="scenes" className="outline-none">
            {board ? (
              <div className="lg:h-[calc(100dvh-12.5rem)] lg:overflow-hidden">
                <Page width="full" className="px-0 pb-6 pt-0 sm:px-0 lg:h-full lg:pb-0">
                  <BoardEditor
                    key={board}
                    token={board}
                    film={film}
                    onBack={() => update({ board: null, film: null })}
                    onSaved={savedNew}
                    onBuildStarted={(name) => update({ film: name })}
                  />
                </Page>
              </div>
            ) : (
              <Page width="wide" className="px-0 sm:px-0">
                <BoardsList selected={null} onSelect={(token) => update({ board: token, film: null })} />
              </Page>
            )}
          </TabsContent>

          <TabsContent value="models" className="outline-none">
            <Page width="wide" className="px-0 sm:px-0">
              <ModelsPanel />
            </Page>
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
