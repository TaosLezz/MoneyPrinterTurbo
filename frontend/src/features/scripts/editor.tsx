"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Download, Layers, Plus, Redo2, Scissors, Trash2, Undo2 } from "lucide-react";

import { Button, ConfirmDialog, Disclosure, Field, IconButton, InlineAlert, Input, Select, Textarea } from "@/components/ui";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { useUndoable } from "@/hooks/use-undoable";
import { api } from "@/lib/api/client";
import { asApiError, type ApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { useQueryClient } from "@tanstack/react-query";
import { recordToDoc, scriptKeys, useSaveScript, useImportText, type ScriptOptions, type ScriptRecord } from "./api";
import { ENGINE_FIELDS, docStats, insertAfter, lineSeconds, mergeWithNext, moveLine, patchLine, removeAt, replaceWithText, sameContent, splitAt, toPlainText, type Doc, type Engine, type Line } from "./editor-model";
import { GeneratePanel } from "./generate-panel";
import { messages } from "./messages";
import { translate, type Locale } from "@/i18n";
import { usePreferences } from "@/stores/preferences";

const AUTOSAVE_MS = 2000;
const TYPING_GROUP_MS = 1200;
const HISTORY = 100;
const DRAFT_VERSION = 1;

function isDoc(value: unknown): value is Doc {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.title === "string" &&
    typeof v.topic === "string" &&
    typeof v.target_engine === "string" &&
    Array.isArray(v.lines) &&
    v.lines.every((line) => line && typeof line === "object" && typeof (line as { text?: unknown }).text === "string")
  );
}

type Pane = "scenes" | "text" | "props";

/**
 * The script editor. Mounted once per script (the parent passes `key`), so that its
 * draft, history and revision belong to that script only.
 */
export function ScriptEditor({ record, options }: { record: ScriptRecord; options: ScriptOptions | undefined }) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const client = useQueryClient();
  const initial = recordToDoc(record);
  const editor = useUndoable<Doc>(initial, HISTORY);
  const doc = editor.value;
  const [revision, setRevision] = useState(record.revision);
  const [savedDoc, setSavedDoc] = useState<Doc>(initial);
  const [active, setActive] = useState(0);
  const [pane, setPane] = useState<Pane>("text");
  const [conflict, setConflict] = useState(false);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [importText, setImportText] = useState("");
  const [confirmReplace, setConfirmReplace] = useState(false);
  const save = useSaveScript();

  const draft = useLocalDraft<Doc>({
    key: `scripts.draft.${record.id}`,
    version: DRAFT_VERSION,
    initial,
    validate: isDoc,
  });

  // A draft from an earlier session (say, a crash before the save) replaces the loaded copy once.
  const adopted = useRef(false);
  useEffect(() => {
    if (adopted.current || !draft.recovered) return;
    adopted.current = true;
    if (!sameContent(draft.value, initial)) editor.setTransient(draft.value);
    // Only the recovered draft matters here; the history starts from there.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft.recovered]);

  // Keep the draft up to date on every change; the hook debounces the write.
  const draftSet = draft.set;
  useEffect(() => {
    draftSet(doc);
  }, [doc, draftSet]);

  const dirty = !sameContent(doc, savedDoc);
  const current = doc.lines[active] ? active : Math.max(0, doc.lines.length - 1);
  const line = doc.lines[current];
  const engine = doc.target_engine;
  const fields = ENGINE_FIELDS[engine];
  const stats = docStats(doc);

  const persist = useCallback(
    async (base: number) => {
      setProblem(null);
      try {
        const saved = await save.mutateAsync({ id: record.id, doc, baseRevision: base });
        setRevision(saved.revision);
        setSavedDoc(recordToDoc(saved));
        setConflict(false);
        draft.discard();
        adopted.current = true;
      } catch (error) {
        const apiError = asApiError(error);
        if (apiError.code === "revision_conflict") setConflict(true);
        else setProblem(apiError);
      }
    },
    // doc is the thing being saved; the rest are stable.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [doc, record.id, save.mutateAsync],
  );

  // Autosave after a short pause, only when something changed and no conflict is open.
  useEffect(() => {
    if (!dirty || conflict) return;
    const timer = setTimeout(() => void persist(revision), AUTOSAVE_MS);
    return () => clearTimeout(timer);
  }, [dirty, conflict, persist, revision]);

  const keepMine = async () => {
    try {
      const latest = await client.fetchQuery({
        queryKey: scriptKeys.one(record.id),
        queryFn: async () => {
          const { data, error, response } = await api.GET("/api/v1/studio/scripts/{script_id}", {
            params: { path: { script_id: record.id } },
          });
          if (!response.ok || !data) throw error ?? new Error("latest");
          return data;
        },
        staleTime: 0,
      });
      setConflict(false);
      await persist(latest.revision);
    } catch (error) {
      setProblem(asApiError(error));
    }
  };

  const takeLatest = async () => {
    try {
      const { data } = await api.GET("/api/v1/studio/scripts/{script_id}", { params: { path: { script_id: record.id } } });
      if (!data) return;
      const latest = recordToDoc(data);
      editor.setTransient(latest);
      setSavedDoc(latest);
      setRevision(data.revision);
      setConflict(false);
      draft.discard();
    } catch (error) {
      setProblem(asApiError(error));
    }
  };

  // Changes that belong to one act (typing one sentence) are one history step. A typing
  // group ends after a short pause; it is tracked with a timer, not the clock during render.
  const typing = useRef<{ index: number; timer: ReturnType<typeof setTimeout> } | null>(null);
  const change = (next: Doc, typingIndex?: number) => {
    if (typingIndex === undefined) {
      if (typing.current) clearTimeout(typing.current.timer);
      typing.current = null;
      editor.set(next);
      return;
    }
    const group = typing.current;
    const endGroup = () => {
      typing.current = null;
    };
    if (group && group.index === typingIndex) {
      clearTimeout(group.timer);
      group.timer = setTimeout(endGroup, TYPING_GROUP_MS);
      editor.setTransient(next);
      return;
    }
    if (group) clearTimeout(group.timer);
    typing.current = { index: typingIndex, timer: setTimeout(endGroup, TYPING_GROUP_MS) };
    editor.set(next);
  };

  const addAfter = (index: number, text = "") => {
    const next = insertAfter(doc, index, text);
    change(next);
    setActive(Math.min(index + 1, next.lines.length - 1));
    setPane("text");
  };
  const splitHere = (index: number, offset: number) => {
    const next = splitAt(doc, index, offset);
    if (next === doc) return;
    change(next);
    setActive(index + 1);
  };
  const mergeNext = (index: number) => {
    if (index + 1 >= doc.lines.length) return;
    change(mergeWithNext(doc, index));
  };
  const remove = (index: number) => {
    if (doc.lines.length === 0) return;
    change(removeAt(doc, index));
    setActive(Math.max(0, index - 1));
  };
  const move = (index: number, to: number) => {
    if (to < 0 || to >= doc.lines.length) return;
    change(moveLine(doc, index, to));
    setActive(to);
  };

  const onTextKey = (event: React.KeyboardEvent<HTMLTextAreaElement>, index: number) => {
    const mod = event.metaKey || event.ctrlKey;
    if (mod && event.key === "Enter" && event.shiftKey) {
      event.preventDefault();
      splitHere(index, event.currentTarget.selectionStart);
    } else if (mod && event.key === "Enter") {
      event.preventDefault();
      addAfter(index);
    } else if (mod && event.key === "Backspace" && event.currentTarget.value === "") {
      event.preventDefault();
      remove(index);
    } else if (event.altKey && event.key === "ArrowUp") {
      event.preventDefault();
      move(index, index - 1);
    } else if (event.altKey && event.key === "ArrowDown") {
      event.preventDefault();
      move(index, index + 1);
    }
  };

  const onRootKey = (event: React.KeyboardEvent<HTMLDivElement>) => {
    const mod = event.metaKey || event.ctrlKey;
    if (mod && !event.shiftKey && event.key.toLowerCase() === "z") {
      event.preventDefault();
      editor.undo();
    } else if (mod && (event.key.toLowerCase() === "y" || (event.shiftKey && event.key.toLowerCase() === "z"))) {
      event.preventDefault();
      editor.redo();
    }
  };

  // The server splits the text into scenes (same rule as the engines); the editor keeps the result.
  const importMutation = useImportText();
  const [pendingLines, setPendingLines] = useState<Line[] | null>(null);
  const applyImport = (lines: Line[]) => {
    change({ ...doc, lines });
    setImportText("");
    setPendingLines(null);
    setConfirmReplace(false);
    setActive(0);
  };
  const runImport = async () => {
    try {
      const body = await importMutation.mutateAsync(importText);
      const lines: Line[] = body.lines.map((item) => ({
        id: item.id || `i${Math.random().toString(36).slice(2, 10)}`,
        speaker: item.speaker ?? null,
        text: item.text,
        voice: item.voice ?? null,
        note: item.note ?? null,
        seconds: item.seconds ?? null,
      }));
      if (doc.lines.length > 0) {
        setPendingLines(lines);
        setConfirmReplace(true);
      } else {
        applyImport(lines);
      }
    } catch (error) {
      setProblem(asApiError(error));
    }
  };

  const engineHref: Record<Engine, string> = {
    local: `/create/local?script=${encodeURIComponent(record.id)}`,
    sitcom: `/create/sitcom?script=${encodeURIComponent(record.id)}`,
    classic: `/create/sources?script=${encodeURIComponent(record.id)}`,
    creative: `/create/creative?script=${encodeURIComponent(record.id)}`,
  };
  const engineLabel: Record<Engine, string> = {
    local: t("engineLocal"),
    classic: t("engineClassic"),
    sitcom: t("engineSitcom"),
    creative: t("engineCreative"),
  };

  const status = conflict
    ? null
    : save.isPending
      ? t("saving")
      : dirty
        ? t("unsaved")
        : t("saved", { revision });

  const paneClass = (name: Pane) => (pane === name ? "flex" : "hidden") + " lg:flex";
  const engineOptions = (["local", "classic", "sitcom", "creative"] as Engine[]).map((value) => ({ value, label: engineLabel[value] }));

  return (
    <div className="flex min-h-0 flex-col gap-4" onKeyDown={onRootKey}>
      {draft.recovered ? (
        <InlineAlert tone="info" title={t("recovered")}>
          <Button variant="ghost" size="sm" onClick={() => { draft.discard(); editor.setTransient(savedDoc); }}>{t("discardDraft")}</Button>
        </InlineAlert>
      ) : null}
      {conflict ? (
        <InlineAlert tone="warning" title={t("conflictTitle")}>
          <span>{t("conflictDescription")}</span>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={() => void keepMine()}>{t("keepMine")}</Button>
            <Button variant="ghost" size="sm" onClick={() => void takeLatest()}>{t("useLatest")}</Button>
          </div>
        </InlineAlert>
      ) : null}
      {problem ? <InlineAlert tone="danger" title={t("saveFailed")}>{problem.message}</InlineAlert> : null}

      <header className="flex flex-col gap-3">
        <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_220px]">
          <Field id="script-title" label={t("titleField")}>
            {({ id }) => <Input id={id} value={doc.title} onChange={(event) => change({ ...doc, title: event.target.value })} maxLength={120} />}
          </Field>
          <Field id="script-topic" label={t("topic")}>
            {({ id }) => <Input id={id} value={doc.topic} onChange={(event) => change({ ...doc, topic: event.target.value })} maxLength={200} />}
          </Field>
          <Field id="script-engine" label={t("engine")}>
            {({ id }) => (
              <Select id={id} value={engine} onValueChange={(value) => change({ ...doc, target_engine: value as Engine })} options={engineOptions} />
            )}
          </Field>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <IconButton label={t("undo")} onClick={editor.undo} disabled={!editor.canUndo}><Undo2 aria-hidden className="size-4" /></IconButton>
          <IconButton label={t("redo")} onClick={editor.redo} disabled={!editor.canRedo}><Redo2 aria-hidden className="size-4" /></IconButton>
          <span className="text-sm text-muted-foreground" aria-live="polite">{status}</span>
          <Button variant="ghost" size="sm" onClick={() => void persist(revision)} disabled={!dirty || save.isPending}>{t("saveNow")}</Button>
          <span className="ml-auto flex flex-wrap items-center gap-2">
            <a href={`/api/v1/studio/scripts/${record.id}/export?format=txt`} download>
              <Button variant="ghost" size="sm" icon={<Download aria-hidden className="size-4" />}>{t("exportTxt")}</Button>
            </a>
            <a href={`/api/v1/studio/scripts/${record.id}/export?format=json`} download>
              <Button variant="ghost" size="sm">{t("exportJson")}</Button>
            </a>
          </span>
        </div>
        <p className="text-xs text-muted-foreground">{t("stats", { words: stats.words, lines: stats.lines, time: formatSeconds(stats.readingSeconds, locale) })}</p>
      </header>

      <div className="flex gap-2 lg:hidden" role="tablist" aria-label={t("editorPanes")}>
        {(["scenes", "text", "props"] as Pane[]).map((name) => (
          <Button key={name} role="tab" aria-selected={pane === name} variant={pane === name ? "secondary" : "ghost"} size="sm" onClick={() => setPane(name)}>
            {name === "scenes" ? t("sceneList") : name === "text" ? t("sceneText") : t("properties")}
          </Button>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-[260px_minmax(0,1fr)_280px]">
        <section aria-label={t("sceneList")} className={`${paneClass("scenes")} min-h-64 flex-col gap-2 rounded-lg border border-border bg-surface p-2`}>
          <div className="flex items-center justify-between px-1">
            <span className="text-sm font-medium text-foreground">{t("sceneList")}</span>
            <IconButton label={t("addScene")} onClick={() => addAfter(current)} disabled={doc.lines.length >= 400}><Plus aria-hidden className="size-4" /></IconButton>
          </div>
          <ol className="flex max-h-[60vh] flex-col gap-1 overflow-auto">
            {doc.lines.length === 0 ? (
              <li className="px-2 py-6 text-center text-sm text-muted-foreground">{t("empty")}</li>
            ) : null}
            {doc.lines.map((item, index) => (
              <li key={item.id}>
                <button
                  type="button"
                  aria-current={index === current ? "true" : undefined}
                  onClick={() => { setActive(index); setPane("text"); }}
                  className={`flex w-full flex-col items-start gap-0.5 rounded-md border px-2 py-1.5 text-left text-sm ${index === current ? "border-accent/50 bg-elevated text-foreground" : "border-transparent text-secondary-foreground hover:bg-hover"}`}
                >
                  <span className="font-mono text-xs tabular-nums text-muted-foreground">{index + 1}</span>
                  <span className="line-clamp-2 w-full break-words">{item.text || "—"}</span>
                  <span className="font-mono text-xs tabular-nums text-muted-foreground">{formatSeconds(lineSeconds(item), locale)}</span>
                </button>
              </li>
            ))}
          </ol>
        </section>

        <section aria-label={t("sceneText")} className={`${paneClass("text")} min-h-80 flex-col gap-3`}>
          {line ? (
            <>
              <Field id="scene-text" label={`${t("sceneText")} ${current + 1}`} hint={t("sceneTextHint")}>
                {({ id, describedBy }) => (
                  <Textarea
                    id={id}
                    aria-describedby={describedBy}
                    value={line.text}
                    rows={10}
                    onChange={(event) => change(patchLine(doc, current, { text: event.target.value }), current)}
                    onKeyDown={(event) => onTextKey(event, current)}
                    className="min-h-56 text-base leading-7"
                  />
                )}
              </Field>
              <div className="flex flex-wrap gap-2">
                <Button variant="ghost" size="sm" icon={<Scissors aria-hidden className="size-4" />} onClick={() => {
                  const el = document.getElementById("scene-text") as HTMLTextAreaElement | null;
                  splitHere(current, el?.selectionStart ?? Math.floor(line.text.length / 2));
                }}>{t("splitScene")}</Button>
                <Button variant="ghost" size="sm" icon={<Layers aria-hidden className="size-4" />} onClick={() => mergeNext(current)} disabled={current + 1 >= doc.lines.length}>{t("mergeScene")}</Button>
                <IconButton label={t("moveUp")} onClick={() => move(current, current - 1)} disabled={current === 0}><ArrowUp aria-hidden className="size-4" /></IconButton>
                <IconButton label={t("moveDown")} onClick={() => move(current, current + 1)} disabled={current + 1 >= doc.lines.length}><ArrowDown aria-hidden className="size-4" /></IconButton>
                <IconButton label={t("removeScene")} variant="ghost" onClick={() => remove(current)}><Trash2 aria-hidden className="size-4" /></IconButton>
              </div>
            </>
          ) : (
            <p className="rounded-lg border border-dashed border-border p-6 text-sm text-muted-foreground">{t("empty")}</p>
          )}
        </section>

        <aside aria-label={t("properties")} className={`${paneClass("props")} flex-col gap-4 rounded-lg border border-border bg-surface p-4`}>
          <h2 className="text-sm font-medium text-foreground">{t("properties")}</h2>
          {line ? (
            <>
              <p className="text-sm text-muted-foreground">
                {t("secondsEstimate", { seconds: formatSeconds(lineSeconds(line), locale) })}
              </p>
              {fields.speaker ? (
                <Field id="prop-speaker" label={t("speaker")}>
                  {({ id }) => <Input id={id} value={line.speaker ?? ""} onChange={(event) => change(patchLine(doc, current, { speaker: event.target.value || null }))} maxLength={40} />}
                </Field>
              ) : null}
              {fields.voice ? (
                <Field id="prop-voice" label={t("voice")} hint={t("voiceHint")}>
                  {({ id }) => <Input id={id} value={line.voice ?? ""} onChange={(event) => change(patchLine(doc, current, { voice: event.target.value || null }))} maxLength={120} />}
                </Field>
              ) : null}
              {fields.seconds ? (
                <Field id="prop-seconds" label={t("seconds")} hint={t("secondsEstimate", { seconds: formatSeconds(lineSeconds(line), locale) })}>
                  {({ id }) => (
                    <Input id={id} type="number" min={0.5} max={600} step={0.5} value={line.seconds ?? ""}
                      onChange={(event) => {
                        const raw = event.target.value;
                        change(patchLine(doc, current, { seconds: raw === "" ? null : Number(raw) }));
                      }} />
                  )}
                </Field>
              ) : null}
              {fields.note ? (
                <Field id="prop-note" label={t("note")} hint={t("noteHint")}>
                  {({ id }) => <Textarea id={id} value={line.note ?? ""} rows={3} maxLength={300} onChange={(event) => change(patchLine(doc, current, { note: event.target.value || null }))} />}
                </Field>
              ) : null}
              {!fields.speaker && !fields.voice && !fields.note && !fields.seconds ? (
                <p className="text-sm text-muted-foreground">{t("noProperties")}</p>
              ) : null}
            </>
          ) : null}
        </aside>
      </div>

      <Disclosure title={t("importTitle")} description={t("importHint")}>
        <div className="flex flex-col gap-2">
          <Textarea aria-label={t("importTitle")} value={importText} onChange={(event) => setImportText(event.target.value)} rows={5} />
          <div>
            <Button variant="secondary" size="sm" onClick={() => void runImport()} disabled={importText.trim() === ""} loading={importMutation.isPending}>
              {t("importAction")}
            </Button>
          </div>
        </div>
      </Disclosure>

      <Disclosure title={t("generateTitle")} description={t("generateHint")}>
        <GeneratePanel
          subject={doc.topic || doc.title}
          scriptText={toPlainText(doc)}
          options={options}
          onUseText={(text) => {
            change(replaceWithText(doc, text));
            setActive(0);
          }}
        />
      </Disclosure>

      <section aria-label={t("make")} className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface p-4">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-foreground">{t("make")}</p>
          <p className="text-xs text-muted-foreground">{t("makeHint")}</p>
        </div>
        {dirty ? (
          <span aria-disabled="true" className="inline-flex h-9 items-center rounded-md bg-elevated px-4 text-sm text-muted-foreground">
            {engine === "local" ? t("make") : t("makeOther", { engine: engineLabel[engine] })}
          </span>
        ) : (
          <Link href={engineHref[engine]} className="inline-flex h-9 items-center rounded-md bg-accent-strong px-4 text-sm font-medium text-accent-foreground">
            {engine === "local" ? t("make") : t("makeOther", { engine: engineLabel[engine] })}
          </Link>
        )}
        {dirty ? <span className="text-xs text-muted-foreground">{t("exportUnavailable")}</span> : null}
      </section>

      <ConfirmDialog
        open={confirmReplace}
        onOpenChange={setConfirmReplace}
        title={t("importReplace")}
        description={t("importReplaceDescription")}
        confirmLabel={t("confirmReplace")}
        cancelLabel={t("cancel")}
        danger
        onConfirm={() => pendingLines && applyImport(pendingLines)}
      />
    </div>
  );
}

export function formatSeconds(value: number, locale: Locale = "vi"): string {
  if (value < 60) return translate(messages, locale)("secondsValue", { count: value.toFixed(value % 1 === 0 ? 0 : 1) });
  const minutes = Math.floor(value / 60);
  const rest = Math.round(value % 60);
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}
