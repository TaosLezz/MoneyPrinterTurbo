"use client";

import { mutationErrorText } from "@/features/mutation-error";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Download, FileText, Plus, Redo2, Sparkles, Undo2 } from "lucide-react";

import { Button, buttonVariants, ConfirmDialog, Field, IconButton, InlineAlert, Input, Select, Textarea } from "@/components/ui";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { useUndoable } from "@/hooks/use-undoable";
import { api } from "@/lib/api/client";
import { asApiError, type ApiError } from "@/lib/api/errors";
import { useT } from "@/i18n";
import { useQueryClient } from "@tanstack/react-query";
import { recordToDoc, scriptKeys, useSaveScript, useImportText, type ScriptOptions, type ScriptRecord } from "./api";
import { ENGINE_FIELDS, MAX_LINES, docStats, insertAfter, lineSeconds, mergeWithNext, moveLine, newLine, newLineId, patchLine, removeAt, replaceWithText, sameContent, splitAt, toPlainText, type Doc, type Engine, type Line } from "./editor-model";
import { formatSeconds } from "./format";
import { GeneratePanel } from "./generate-panel";
import { SceneRow } from "./scene-row";
import { messages } from "./messages";
import { usePreferences } from "@/stores/preferences";

export { formatSeconds } from "./format";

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

/** Which tool is open under the scenes: importing text or writing with AI. */
export type ScriptPanel = "import" | "ai" | null;
type Pane = "doc" | "props";

/**
 * The script editor. Mounted once per script (the parent passes `key`), so that its
 * draft, history and revision belong to that script only.
 * Layout: a header with the name in place and one main action; the scenes as a document;
 * the properties of the chosen scene in a narrow pane that is absent when nothing can be set.
 */
export function ScriptEditor({ record, options, initialPanel = null }: { record: ScriptRecord; options: ScriptOptions | undefined; initialPanel?: ScriptPanel }) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  const client = useQueryClient();
  const initial = recordToDoc(record);
  const editor = useUndoable<Doc>(initial, HISTORY);
  const doc = editor.value;
  const [revision, setRevision] = useState(record.revision);
  const [savedDoc, setSavedDoc] = useState<Doc>(initial);
  const [active, setActive] = useState(0);
  const [pane, setPane] = useState<Pane>("doc");
  const [panel, setPanel] = useState<ScriptPanel>(initialPanel);
  const [conflict, setConflict] = useState(false);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [importText, setImportText] = useState("");
  const [confirmReplace, setConfirmReplace] = useState(false);
  const caret = useRef<{ index: number; offset: number }>({ index: -1, offset: 0 });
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
  const hasProps = fields.speaker || fields.voice || fields.note || fields.seconds;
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
    setPane("doc");
  };
  const duplicate = (index: number) => {
    if (doc.lines.length >= MAX_LINES) return;
    const copy: Line = { ...doc.lines[index], id: newLineId() };
    change({ ...doc, lines: [...doc.lines.slice(0, index + 1), copy, ...doc.lines.slice(index + 1)] });
    setActive(index + 1);
  };
  const splitHere = (index: number, offset: number) => {
    const next = splitAt(doc, index, offset);
    if (next === doc) return;
    change(next);
    setActive(index + 1);
  };
  const caretFor = (index: number) => {
    const text = doc.lines[index]?.text ?? "";
    return caret.current.index === index ? Math.min(caret.current.offset, text.length) : Math.floor(text.length / 2);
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
    setPanel(null);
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

  const engineOptions = (["local", "classic", "sitcom", "creative"] as Engine[]).map((value) => ({ value, label: engineLabel[value] }));
  const makeLabel = engine === "local" ? t("make") : t("makeOther", { engine: engineLabel[engine] });
  const togglePanel = (name: Exclude<ScriptPanel, null>) => setPanel((open) => (open === name ? null : name));

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4" onKeyDown={onRootKey}>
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
      {problem ? <InlineAlert tone="danger" title={t("saveFailed")}>{mutationErrorText(problem)}</InlineAlert> : null}

      <header className="flex flex-col gap-3 border-b border-border pb-4">
        <div className="flex flex-wrap items-center gap-3">
          <input
            aria-label={t("titleField")}
            placeholder={t("untitled")}
            value={doc.title}
            maxLength={120}
            onChange={(event) => change({ ...doc, title: event.target.value })}
            className="min-w-0 flex-1 rounded-md bg-transparent px-1 py-1 text-xl font-semibold tracking-tight text-foreground outline-none placeholder:text-muted-foreground hover:bg-hover focus:bg-elevated focus-visible:ring-2 focus-visible:ring-ring/50"
          />
          {dirty || doc.lines.length === 0 ? (
            <span
              aria-disabled="true"
              title={doc.lines.length === 0 ? t("needScene") : t("exportUnavailable")}
              className={`${buttonVariants({ variant: "primary" })} cursor-not-allowed opacity-50`}
            >
              {makeLabel}
            </span>
          ) : (
            <Link href={engineHref[engine]} className={buttonVariants({ variant: "primary" })}>
              {makeLabel}
            </Link>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          <Field id="script-topic" label={t("topic")} className="flex-row items-center gap-2">
            {({ id }) => <Input id={id} className="h-8 w-56" value={doc.topic} onChange={(event) => change({ ...doc, topic: event.target.value })} maxLength={200} />}
          </Field>
          <Field id="script-engine" label={t("engine")} className="flex-row items-center gap-2">
            {() => <Select value={engine} onValueChange={(value) => change({ ...doc, target_engine: value as Engine })} options={engineOptions} size="sm" className="w-44" />}
          </Field>
          <span className="ml-auto text-sm tabular-nums text-muted-foreground">
            {t("totalLength", { lines: stats.lines, time: formatSeconds(stats.readingSeconds, locale) })}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <IconButton label={t("undo")} onClick={editor.undo} disabled={!editor.canUndo}><Undo2 aria-hidden className="size-4" /></IconButton>
          <IconButton label={t("redo")} onClick={editor.redo} disabled={!editor.canRedo}><Redo2 aria-hidden className="size-4" /></IconButton>
          <span className="px-2 text-sm text-muted-foreground" aria-live="polite">{status}</span>
          {dirty ? <span className="text-xs text-muted-foreground">{t("exportUnavailable")}</span> : null}
          <Button variant="ghost" size="sm" onClick={() => void persist(revision)} disabled={!dirty || save.isPending}>{t("saveNow")}</Button>
          <span className="ml-auto flex flex-wrap items-center gap-1">
            <Button variant={panel === "ai" ? "secondary" : "ghost"} size="sm" aria-pressed={panel === "ai"} icon={<Sparkles aria-hidden className="size-4" />} onClick={() => togglePanel("ai")}>
              {t("writeWithAi")}
            </Button>
            <Button variant={panel === "import" ? "secondary" : "ghost"} size="sm" aria-pressed={panel === "import"} icon={<FileText aria-hidden className="size-4" />} onClick={() => togglePanel("import")}>
              {t("importText")}
            </Button>
            <a href={`/api/v1/studio/scripts/${record.id}/export?format=txt`} download className={buttonVariants({ variant: "ghost", size: "sm" })}>
              <Download aria-hidden className="size-4" />
              {t("exportTxt")}
            </a>
            <a href={`/api/v1/studio/scripts/${record.id}/export?format=json`} download className={`${buttonVariants({ variant: "ghost", size: "sm" })} hidden sm:inline-flex`}>
              {t("exportJson")}
            </a>
          </span>
        </div>
      </header>

      <div className={`grid min-h-0 flex-1 gap-6 ${hasProps ? "lg:grid-cols-[minmax(0,1fr)_240px]" : ""} lg:overflow-y-auto lg:pb-8`}>
        <section aria-label={t("sceneList")} className={`${pane === "doc" ? "flex" : "hidden"} min-w-0 flex-col gap-3 lg:flex`}>
          {doc.lines.length === 0 ? (
            <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed border-border p-6">
              <p className="text-sm text-muted-foreground">{t("emptyScenes")}</p>
              <Button variant="secondary" size="sm" icon={<Plus aria-hidden className="size-4" />} onClick={() => change({ ...doc, lines: [newLine()] })}>
                {t("addFirstScene")}
              </Button>
            </div>
          ) : (
            <>
              <ol className="flex flex-col">
                {doc.lines.map((item, index) => (
                  <SceneRow
                    key={item.id}
                    index={index}
                    line={item}
                    total={doc.lines.length}
                    active={index === current}
                    showProperties={hasProps}
                    onActivate={() => setActive(index)}
                    onTextChange={(text) => {
                      change(patchLine(doc, index, { text }), index);
                    }}
                    onTextKey={(event) => onTextKey(event, index)}
                    onCaret={(offset) => {
                      caret.current = { index, offset };
                    }}
                    onSplit={() => splitHere(index, caretFor(index))}
                    onMerge={() => mergeNext(index)}
                    onMove={(to) => move(index, to)}
                    onDuplicate={() => duplicate(index)}
                    onRemove={() => remove(index)}
                    onProperties={() => { setActive(index); setPane("props"); }}
                  />
                ))}
              </ol>
              <Button variant="ghost" size="sm" className="self-start" icon={<Plus aria-hidden className="size-4" />} onClick={() => addAfter(current)} disabled={doc.lines.length >= MAX_LINES}>
                {t("addScene")}
              </Button>
            </>
          )}

          {panel === "import" ? (
            <section aria-label={t("importTitle")} className="mt-4 flex flex-col gap-3 border-t border-border pt-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex flex-col gap-0.5">
                  <h2 className="text-sm font-medium text-foreground">{t("importTitle")}</h2>
                  <p className="text-sm text-muted-foreground">{t("importHint")}</p>
                </div>
                <Button variant="ghost" size="sm" onClick={() => setPanel(null)}>{t("close")}</Button>
              </div>
              <Textarea aria-label={t("importTitle")} value={importText} onChange={(event) => setImportText(event.target.value)} rows={6} />
              <div>
                <Button variant="primary" size="sm" onClick={() => void runImport()} disabled={importText.trim() === ""} loading={importMutation.isPending}>
                  {t("importAction")}
                </Button>
              </div>
            </section>
          ) : null}

          {panel === "ai" ? (
            <section aria-label={t("generateTitle")} className="mt-4 flex flex-col gap-3 border-t border-border pt-5">
              <div className="flex justify-end">
                <Button variant="ghost" size="sm" onClick={() => setPanel(null)}>{t("close")}</Button>
              </div>
              <GeneratePanel
                subject={doc.topic || doc.title}
                scriptText={toPlainText(doc)}
                options={options}
                onUseText={(text) => {
                  change(replaceWithText(doc, text));
                  setActive(0);
                  setPanel(null);
                }}
              />
            </section>
          ) : null}
        </section>

        {hasProps && line ? (
          <aside aria-label={t("properties")} className={`${pane === "props" ? "flex" : "hidden"} min-w-0 flex-col gap-4 lg:flex lg:border-l lg:border-border lg:pl-6`}>
            <Button variant="ghost" size="sm" className="self-start lg:hidden" onClick={() => setPane("doc")}>{t("backToScenes")}</Button>
            <div className="flex flex-col gap-0.5">
              <h2 className="text-sm font-medium text-foreground">{t("properties")}</h2>
              <p className="font-mono text-sm tabular-nums text-muted-foreground">{t("sceneNumber", { number: current + 1 })}</p>
            </div>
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
                  <Input id={id} type="number" min={0.5} max={600} step={0.5} value={line.seconds ?? ""} className="font-mono tabular-nums"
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
          </aside>
        ) : null}
      </div>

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
