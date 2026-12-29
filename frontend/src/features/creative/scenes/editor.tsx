"use client";

import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, RotateCcw } from "lucide-react";

import { Button, ErrorState, Field, InlineAlert, NumberField, Skeleton, Textarea } from "@/components/ui";
import { PageWorkspace } from "@/components/layout/page";
import { ApiError, asApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { logicMessages } from "../messages.logic";
import { cn } from "@/lib/utils/cn";
import { changedShots, groupProblems, NARRATION_MAX, SCENE_DURATION_MAX, validateShot, type ShotDraft } from "../logic";
import { scenesKeys, useBoard, useSaveBoard, type BoardDetail, type EditResult } from "./api";
import { BuildPanel } from "./build";
import { scenesMessages } from "./messages";

/** Loads one storyboard and edits it. The editor is keyed by the revision, so a reload starts clean. */
export function BoardEditor({
  token,
  onBack,
  onSaved,
  film,
  onBuildStarted,
}: {
  token: string;
  onBack: () => void;
  onSaved: (result: EditResult) => void;
  film: string | null;
  onBuildStarted: (film: string) => void;
}) {
  const t = useT(scenesMessages);
  const board = useBoard(token);

  if (board.isPending) return <Skeleton className="h-[60vh] w-full" />;
  if (board.isError) {
    const error = asApiError(board.error);
    if (error.status === 404) return <ErrorState title={t("notFound")} retryLabel={t("backToList")} onRetry={onBack} />;
    return <ErrorState title={t("loadFailed")} cause={error.message} retryLabel={t("retry")} onRetry={() => void board.refetch()} />;
  }
  return <EditorBody key={board.data.revision} detail={board.data} onBack={onBack} onSaved={onSaved} film={film} onBuildStarted={onBuildStarted} />;
}

function EditorBody({
  detail,
  onBack,
  onSaved,
  film,
  onBuildStarted,
}: {
  detail: BoardDetail;
  onBack: () => void;
  onSaved: (result: EditResult) => void;
  film: string | null;
  onBuildStarted: (film: string) => void;
}) {
  const t = useT(scenesMessages);
  const lt = useT(logicMessages);
  const queryClient = useQueryClient();
  const original: ShotDraft[] = detail.shots_detail.map((s) => ({
    id: String(s.id),
    narration: String(s.narration ?? ""),
    duration: Number(s.seconds),
  }));
  const [title, setTitle] = useState(detail.title);
  const [shots, setShots] = useState<ShotDraft[]>(original);
  const [selected, setSelected] = useState(0);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [conflict, setConflict] = useState(false);
  const save = useSaveBoard(detail.id);

  const edits = changedShots(original, shots);
  const titleChanged = title.trim() !== detail.title;
  const dirty = edits.length > 0 || titleChanged;
  const current = shots[selected];
  const shotError = current ? validateShot(current, lt) : null;
  const groups = groupProblems(detail.problems, shots.map((s) => s.id));
  const canSave = dirty && shotError === null && shots.every((s) => validateShot(s, lt) === null) && title.trim().length > 0;

  const updateCurrent = (patch: Partial<ShotDraft>) =>
    setShots((list) => list.map((s, i) => (i === selected ? { ...s, ...patch } : s)));

  const submit = () => {
    setProblem(null);
    setConflict(false);
    save.mutate(
      { revision: detail.revision, title: titleChanged ? title.trim() : null, shots: edits.map((edit) => ({ ...edit, hud_text: {} })) },
      {
        onSuccess: (result) => onSaved(result),
        onError: (error) => {
          const found = asApiError(error);
          if (found.code === "stale_revision") setConflict(true);
          else setProblem(found);
        },
      },
    );
  };

  const reload = () => {
    void queryClient.invalidateQueries({ queryKey: scenesKeys.board(detail.id) });
  };

  return (
    <PageWorkspace>
      <div className="flex min-h-0 flex-1 flex-col gap-4 lg:h-full">
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="ghost" size="sm" icon={<ArrowLeft />} onClick={onBack} className="lg:hidden">
            {t("backToList")}
          </Button>
          <span className="min-w-0 flex-1 truncate text-sm font-medium">{detail.title}</span>
          {dirty ? <span className="text-xs text-warning">{t("dirty")}</span> : null}
          <Button variant="secondary" size="sm" icon={<RotateCcw />} disabled={!dirty || save.isPending} onClick={() => { setTitle(detail.title); setShots(original); setProblem(null); }}>
            {t("discard")}
          </Button>
          <Button size="sm" loading={save.isPending} disabled={!canSave} onClick={submit}>
            {save.isPending ? t("saving") : t("save")}
          </Button>
        </div>

        {conflict ? (
          <InlineAlert tone="warning">
            <span className="flex flex-wrap items-center gap-3">
              {t("conflict")}
              <Button variant="secondary" size="sm" onClick={reload}>{t("reload")}</Button>
            </span>
          </InlineAlert>
        ) : null}
        {problem ? <InlineAlert tone="danger" title={t("saveFailed")}>{problem.message}{problem.hint ? ` ${problem.hint}` : ""}</InlineAlert> : null}

        <div className="grid min-h-0 flex-1 gap-6 lg:grid-cols-[220px_minmax(0,1fr)_320px]">
          {/* Scenes */}
          <nav aria-label={t("scenes")} className="flex min-h-0 flex-col gap-2 lg:overflow-y-auto">
            <h2 className="text-sm font-medium">{t("scenes")}</h2>
            {shots.length === 0 ? <p className="text-sm text-muted-foreground">{t("noShots")}</p> : null}
            <ol className="flex flex-col">
              {shots.map((shot, index) => {
                const meta = detail.shots_detail[index];
                const active = index === selected;
                const hasProblem = groups.some((g) => g.scene === shot.id);
                const edited = edits.some((e) => e.id === shot.id);
                return (
                  <li key={shot.id}>
                    <button
                      type="button"
                      aria-current={active ? "step" : undefined}
                      onClick={() => setSelected(index)}
                      className={cn(
                        "flex w-full items-center gap-3 border-l-2 py-2 pl-3 text-left text-sm transition-colors hover:bg-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                        active ? "border-accent bg-surface" : "border-transparent",
                      )}
                    >
                      <span className="font-mono text-xs tabular-nums text-muted-foreground">{String(index + 1).padStart(2, "0")}</span>
                      <span className="min-w-0 flex-1 truncate">{meta?.visual ? String(meta.visual) : shot.id}</span>
                      {hasProblem ? <span aria-label={t("rowHasProblem")} className="size-1.5 rounded-full bg-danger" /> : null}
                      {edited ? <span aria-label={t("rowEdited")} className="size-1.5 rounded-full bg-warning" /> : null}
                    </button>
                  </li>
                );
              })}
            </ol>
          </nav>

          {/* Picture and preview */}
          <section aria-label={t("picture")} className="flex min-w-0 flex-col gap-3">
            <Picture detail={detail} selected={selected} />
            {current ? (
              <div className="flex flex-col gap-1">
                <span className="text-xs font-medium text-muted-foreground">{t("visual")}</span>
                <p className="text-sm leading-6">{String(detail.shots_detail[selected]?.visual ?? "")}</p>
              </div>
            ) : null}
            <BuildPanel detail={detail} dirty={dirty} film={film} onStarted={onBuildStarted} />
          </section>

          {/* Properties */}
          <section aria-label={t("properties")} className="flex min-h-0 flex-col gap-5 lg:overflow-y-auto">
            <h2 className="text-sm font-medium">{t("properties")}</h2>
            <Field id="board-title" label={t("title")}>
              <input
                id="board-title"
                value={title}
                maxLength={200}
                onChange={(event) => setTitle(event.target.value)}
                className="h-10 w-full rounded-md border border-border bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              />
            </Field>
            {current ? (
              <>
                <Field id="scene-narration" label={t("narration")} error={shotError ?? undefined}>
                  <Textarea
                    id="scene-narration"
                    value={current.narration}
                    onChange={(event) => updateCurrent({ narration: event.target.value })}
                    maxLength={NARRATION_MAX}
                    counterLabel={(count, max) => t("narrationCount", { count, max })}
                    rows={4}
                    autoGrow
                    invalid={shotError !== null}
                  />
                </Field>
                <Field id="scene-duration" label={t("duration")} hint={`0–${SCENE_DURATION_MAX} ${t("durationUnit")}`}>
                  <NumberField
                    id="scene-duration"
                    value={current.duration}
                    onValueChange={(value) => updateCurrent({ duration: value ?? 0 })}
                    min={0.5}
                    max={SCENE_DURATION_MAX}
                    step={0.5}
                    precision={1}
                    unit={t("durationUnit")}
                  />
                </Field>
              </>
            ) : null}
            <section aria-labelledby="board-checks" className="flex flex-col gap-2">
              <h3 id="board-checks" className="text-sm font-medium">{t("checks")}</h3>
              {groups.length === 0 ? (
                <p className="text-sm text-muted-foreground">{t("checksOk")}</p>
              ) : (
                groups.map((group) => (
                  <div key={group.scene ?? "general"} className="flex flex-col gap-1 border-l-2 border-danger pl-3">
                    <span className="text-xs font-medium">{group.scene ?? t("checksGeneral")}</span>
                    {group.items.map((item) => (
                      <p key={item} className="text-sm text-muted-foreground">{item}</p>
                    ))}
                  </div>
                ))
              )}
            </section>
            {detail.facts.length > 0 ? (
              <section aria-labelledby="board-facts" className="flex flex-col gap-2">
                <h3 id="board-facts" className="text-sm font-medium">{t("facts")}</h3>
                <ul className="flex flex-col gap-2">
                  {detail.facts.map((fact, index) => (
                    <li key={index} className="flex flex-col gap-0.5 text-sm">
                      <span>{String(fact.claim ?? "")}</span>
                      {fact.verified === false ? <span className="text-xs text-warning">{t("factUnverified")}</span> : null}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
          </section>
        </div>
      </div>
    </PageWorkspace>
  );
}

/** A still or the film at the selected scene. Without a finished film, no picture is invented. */
function Picture({ detail, selected }: { detail: BoardDetail; selected: number }) {
  const t = useT(scenesMessages);
  const video = useRef<HTMLVideoElement>(null);
  const start = Number(detail.shots_detail[selected]?.start ?? 0);
  const url = detail.film?.url ?? null;

  const seek = () => {
    if (video.current && Number.isFinite(start)) video.current.currentTime = start;
  };
  // Choosing a scene jumps the film to its second.
  useEffect(() => {
    seek();
    // seek reads the current start only; the effect follows the selected scene.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, start]);

  if (!url) {
    return (
      <div className="flex aspect-video w-full items-center justify-center rounded-lg border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
        {t("noStill")}
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-2">
      <video
        ref={video}
        key={url}
        src={url}
        poster={detail.film?.poster ?? undefined}
        controls
        preload="metadata"
        onLoadedMetadata={seek}
        className="aspect-video w-full rounded-lg bg-background"
        aria-label={t("picture")}
      />
      <p className="text-xs text-muted-foreground">{t("fromFilm")}</p>
    </div>
  );
}
