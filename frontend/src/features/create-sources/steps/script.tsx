"use client";

import { mutationErrorText } from "@/features/mutation-error";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { InlineAlert } from "@/components/ui/states";
import { Select } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Textarea } from "@/components/ui/textarea";
import { useT } from "@/i18n";
import { useDefaultPrompt, useGenerateScript, useKeywords, usePromptPreview, useScriptRun, type GenerateRun } from "../api";
import { useSettingsValues } from "@/features/settings/api";
import { useScriptOptions } from "@/features/scripts/api";
import { LoomScriptWriter } from "../loomloom/script-writer";
import Link from "next/link";
import { messages } from "../messages";
import type { Params } from "../state";
import { Advanced, FieldFrom, fieldOf, languageName, type StepCommon } from "./shared";


/** The select needs a real value for "auto"; the request takes an empty language for it. */
const AUTO = "auto";

type Undo = { label: string; patch: Partial<Params> };

export function StepScript({ common }: { common: StepCommon }) {
  const t = useT(messages);
  const { form, set, idPrefix } = common;
  // Which writer makes the script: the local model (this step's AI button) or the LoomLoom batch (its own panel).
  const writerKind = form.writerKind === "loomloom" ? "loomloom" : "local";
  const languages = fieldOf(common.catalogue, "video_language")?.options?.map((option) => String(option.value)).filter(Boolean) ?? [];
  if (form.video_language && !languages.includes(String(form.video_language))) languages.push(String(form.video_language));
  const generate = useGenerateScript();
  const [jobId, setJobId] = useState<string | null>(null);
  const run = useScriptRun(jobId);
  const [problem, setProblem] = useState<string | null>(null);
  // One undo for the last action that overwrote fields (clear, write by AI, restore). Undo puts the old values back.
  const [undo, setUndo] = useState<Undo | null>(null);
  const defaultPrompt = useDefaultPrompt();
  const preview = usePromptPreview();
  const keywords = useKeywords();
  const writer = useScriptOptions();
  const settings = useSettingsValues();
  const path = "app.llm_provider";
  const saved = settings.data?.values?.[path];
  const selected = String((common.saving ? common.settingValues[path] : saved) ?? saved ?? "");
  const saveError = common.persistError(path);
  const [shown, setShown] = useState<string | null>(null);
  const applied = useRef<string | null>(null);

  const finished = run.data && run.data.job_id === jobId ? run.data : null;
  useEffect(() => {
    if (!finished || applied.current === finished.job_id) return;
    // Writing the answer of a finished job into the form is the one place this must happen (external job state).
    if (finished.state === "done" && finished.result) {
      applied.current = finished.job_id;
      // The undo is recorded when the answer is written: the job's own result is the external state this effect syncs.
      // eslint-disable-next-line react-hooks/set-state-in-effect -- records the undo for the overwrite made just above
      setUndo({ label: t("undoRewrite"), patch: { video_script: String(form.video_script ?? ""), video_terms: String(form.video_terms ?? "") } });
      set({ video_script: finished.result.script, video_terms: finished.result.keywords.join(", ") });
    } else if (["failed", "cancelled", "interrupted"].includes(finished.state)) {
      applied.current = finished.job_id;
      setProblem(finished.problem?.message || t("scriptFailedDefault"));
    }
    // The run is the input; set is recreated each render but only writes once per job.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [finished?.job_id, finished?.state]);
  const writing = generate.isPending || (finished !== null && ["queued", "running"].includes(finished.state));

  const start = () => {
    setProblem(null);
    const subject = String(form.video_subject ?? "").trim();
    if (!subject) {
      setProblem(t("subjectNeeded"));
      return;
    }
    generate.mutate(
      {
        subject,
        language: String(form.video_language ?? ""),
        paragraphs: Number(form.paragraph_number ?? 1),
        style_prompt: String(form.video_script_prompt ?? ""),
        system_prompt: String(form.custom_system_prompt ?? ""),
        match_keywords_to_script: Boolean(form.match_materials_to_script),
        idempotency_key: `sources-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`,
      },
      {
        onSuccess: (r: GenerateRun) => setJobId(r.job_id),
        onError: (e: unknown) => setProblem(mutationErrorText(e)),
      },
    );
  };

  const clear = (field: "video_script" | "video_terms") => {
    setUndo({ label: t("undoClear"), patch: { [field]: String(form[field] ?? "") } });
    set({ [field]: "" });
  };

  /** Puts the real default system prompt of the server in the field (not an empty box). */
  const restoreSystemPrompt = () => {
    const current = String(form.custom_system_prompt ?? "");
    setUndo({ label: t("undoRestoreDefault"), patch: { custom_system_prompt: current } });
    set({ custom_system_prompt: defaultPrompt.data?.system_prompt ?? "" });
  };

  /** "Lấy từ khóa": keywords from the script (or the topic). Aigei gets Chinese keywords, the old page did the same. */
  const fetchKeywords = (language: "zh" | "en") => {
    setProblem(null);
    keywords.mutate(
      {
        video_subject: String(form.video_subject ?? ""),
        video_script: String(form.video_script ?? ""),
        match_script_order: Boolean(form.match_materials_to_script),
        keyword_language: language,
      },
      {
        onSuccess: (out) => {
          setUndo({ label: t("undoAigei"), patch: { video_terms: String(form.video_terms ?? "") } });
          set({ video_terms: out.terms.join(", ") });
        },
        onError: (error) => setProblem(mutationErrorText(error)),
      },
    );
  };

  const toggleFinalPrompt = () => {
    if (shown !== null) {
      setShown(null);
      return;
    }
    preview.mutate(
      {
        video_subject: String(form.video_subject ?? ""),
        language: String(form.video_language ?? ""),
        paragraph_number: Number(form.paragraph_number ?? 1),
        video_script_prompt: String(form.video_script_prompt ?? ""),
        custom_system_prompt: String(form.custom_system_prompt ?? ""),
      },
      { onSuccess: (out) => setShown(out.prompt), onError: () => setShown(null) },
    );
  };

  return (
    <div className="flex flex-col gap-6">
      <Field id={`${idPrefix}-writer-service`} label={t("writerService")}
        hint={t(writerKind === "loomloom" ? "writerBatch" : "writerShared")}
        error={saveError ? (saveError === "pending" ? t("settingPending") : saveError) : undefined}>
        {({ id, describedBy }) => (
          <Select id={id} aria-describedby={describedBy} value={selected}
            disabled={!settings.data || common.saving || writing || keywords.isPending}
            options={(settings.data?.providers ?? []).map((p) => ({
              value: p.id, label: p.label, description: p.ready ? undefined : t("writerSetup"),
            }))}
            onValueChange={(value) => common.persist(path, value, true)} />
        )}
      </Field>
      {settings.isError ? (
        <Button variant="outline" onClick={() => void settings.refetch()}>{t("retry")}</Button>
      ) : null}
      <LoomScriptWriter form={form} set={set} idPrefix={idPrefix} writer={writerKind} onWriterChange={(writerKind) => set({ writerKind })} />
      <Field id={`${idPrefix}-video_subject`} label={t("subjectLabel")} hint={t("subjectHint")}>
        {({ id, describedBy, invalid }) => (
          <Input
            id={id}
            aria-describedby={describedBy}
            invalid={invalid}
            maxLength={500}
            placeholder={t("subjectPlaceholder")}
            value={String(form.video_subject ?? "")}
            onChange={(e) => set({ video_subject: e.target.value })}
          />
        )}
      </Field>

      <Field id={`${idPrefix}-video_language`} label={t("languageLabel")}>
        {({ id, describedBy }) => (
          <Select
            id={id}
            aria-describedby={describedBy}
            value={String(form.video_language ?? "") || AUTO}
            options={[AUTO, ...languages].map((code) => ({ value: code, label: languageName(code === AUTO ? "" : code, t("languageAuto")) }))}
            onValueChange={(v) => set({ video_language: v === AUTO ? "" : v })}
          />
        )}
      </Field>

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <label htmlFor={`${idPrefix}-video_script`} className="text-sm font-medium text-secondary-foreground">{t("scriptLabel")}</label>
          {writerKind === "local" ? (
            <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:flex-wrap max-sm:[&_button]:h-auto max-sm:[&_button]:whitespace-normal">
              {String(form.video_script ?? "") !== "" ? (
                <Button variant="ghost" size="sm" onClick={() => clear("video_script")}>{t("scriptClear")}</Button>
              ) : null}
              {undo ? (
                <Button variant="ghost" size="sm" onClick={() => { set(undo.patch); setUndo(null); }}>
                  {undo.label}
                </Button>
              ) : null}
              <Button variant="secondary" size="sm" loading={writing} disabled={writing || common.saving} onClick={start}>
                {writing ? t("scriptWriting") : t("scriptWrite")}
              </Button>
            </div>
          ) : null}
        </div>
        <Textarea
          id={`${idPrefix}-video_script`}
          rows={8}
          maxLength={20000}
          placeholder={t("scriptPlaceholder")}
          value={String(form.video_script ?? "")}
          onChange={(e) => set({ video_script: e.target.value })}
        />
        {problem ? <InlineAlert tone="danger" title={t("scriptFailedTitle")}>{problem}</InlineAlert> : null}
      </div>

      <Field id={`${idPrefix}-video_terms`} label={t("termsLabel")} hint={t("termsHint")}>
        {({ id, describedBy }) => (
          <Input id={id} aria-describedby={describedBy} value={String(form.video_terms ?? "")} onChange={(e) => set({ video_terms: e.target.value })} />
        )}
      </Field>
      <div className="-mt-4 flex flex-wrap items-center gap-2">
        <Button variant="ghost" size="sm" aria-describedby={writer.data && !writer.data.writer.ready ? `${idPrefix}-writer` : undefined} loading={keywords.isPending} disabled={common.saving || keywords.isPending || (!form.video_subject && !form.video_script)} onClick={() => fetchKeywords("en")}>
          {t("keywordsFetch")}
        </Button>
        {form.video_source === "aigei" ? (
          <Button variant="ghost" size="sm" loading={keywords.isPending} disabled={common.saving || keywords.isPending || (!form.video_subject && !form.video_script)} onClick={() => fetchKeywords("zh")}>
            {t("keywordsChinese")}
          </Button>
        ) : null}
      </div>
      {writer.data && !writer.data.writer.ready ? (
        <p id={`${idPrefix}-writer`} className="-mt-3 text-xs text-muted-foreground">
          {t("writerNotReady", { reason: writer.data.writer.reason })}{" "}
          <Link className="text-accent underline underline-offset-4" href="/settings/llm">{t("sourceOpenSettings")}</Link>
        </p>
      ) : null}

      <Advanced title={t("advanced")}>
        <div id={`${idPrefix}-paragraph_number`}>
          <Slider
            id={`${idPrefix}-paragraph-slider`}
            label={t("paragraphsLabel")}
            value={Number(form.paragraph_number ?? 1)}
            min={1}
            max={10}
            step={1}
            onValueChange={(v) => set({ paragraph_number: v })}
          />
        </div>
        <Field id={`${idPrefix}-video_script_prompt`} label={t("requirementsLabel")} hint={t("requirementsHint")}>
          {({ id, describedBy }) => (
            <Textarea id={id} aria-describedby={describedBy} rows={3} maxLength={2000} value={String(form.video_script_prompt ?? "")} onChange={(e) => set({ video_script_prompt: e.target.value })} />
          )}
        </Field>
        <Field id={`${idPrefix}-custom_system_prompt`} label={t("systemLabel")} hint={t("systemHint")}>
          {({ id, describedBy }) => (
            <Textarea
              id={id}
              aria-describedby={describedBy}
              rows={5}
              maxLength={8000}
              value={String(form.custom_system_prompt ?? "")}
              onChange={(e) => { setUndo(null); set({ custom_system_prompt: e.target.value }); }}
            />
          )}
        </Field>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" size="sm" disabled={!defaultPrompt.data?.system_prompt} onClick={restoreSystemPrompt}>
            {t("systemRestore")}
          </Button>
          <Button variant="ghost" size="sm" loading={preview.isPending} onClick={toggleFinalPrompt}>
            {shown === null ? t("promptShow") : t("promptHide")}
          </Button>
        </div>
        {preview.isError ? <InlineAlert tone="danger" title={t("promptFailed")}>{mutationErrorText(preview.error)}</InlineAlert> : null}
        {shown !== null ? (
          <div className="flex flex-col gap-2">
            <p className="text-xs text-muted-foreground">{t("promptHint")}</p>
            <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-md border border-border bg-elevated p-3 text-xs leading-5 text-secondary-foreground">{shown}</pre>
          </div>
        ) : null}
        <FieldFrom common={common} param="match_materials_to_script" />
      </Advanced>
    </div>
  );
}
