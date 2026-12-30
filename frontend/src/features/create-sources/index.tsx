"use client";

import { mutationErrorText } from "@/features/mutation-error";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Clapperboard, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, InlineAlert } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { Checkbox } from "@/components/ui/checkbox";
import { narrationInputs, narrationKey } from "./narration";
import { PageWorkspace } from "@/components/layout/page";
import { CreateSummary } from "@/components/layout/create-frame";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { asApiError, type ApiError } from "@/lib/api/errors";
import type { RestoreOut } from "./api";
import { api, unwrap } from "@/lib/api/client";
import { cn } from "@/lib/utils/cn";
import { useCatalogue, useCheck, useGenerateVideo, useQuote, useRestore, type QuoteOut } from "./api";
import { useT } from "@/i18n";
import { messages } from "./messages";
import { StepExport } from "./steps/export";
import { StepImage } from "./steps/image";
import { StepMusic } from "./steps/music";
import { StepScript } from "./steps/script";
import { StepSubtitle } from "./steps/subtitle";
import { StepVoice } from "./steps/voice";
import type { StepCommon } from "./steps/shared";
import { parseItemIds, preloadLibraryItems } from "./library-items";
import { useSettingPersist } from "./settings-persist";
import { FILES_KEY, FILES_VERSION, isFileMap, type FileMeta, type FileMetaMap } from "./state";
import {
  buildParams,
  CONSENT_FLAG,
  DEFAULT_PARAMS,
  DRAFT_KEY,
  DRAFT_VERSION,
  STEPS,
  isParams,
  mergeDraft,
  missingByStep,
  stepOfProblem,
  presetToDraftPatch,
  summaryLines,
  type CheckOut,
  type Params,
  type StepId,
} from "./state";

/** The sessionStorage key a settings preset is handed over with ("Mở trong Tạo video"). */
const PRESET_HANDOVER_KEY = "mpt.preset-handover";

const STEP_MESSAGE = {
  script: "stepScript",
  image: "stepImage",
  voice: "stepVoice",
  music: "stepMusic",
  subtitle: "stepSubtitle",
  export: "stepExport",
} as const satisfies Record<StepId, keyof typeof messages.vi>;

// The named paid-voice consent (useapi_voice) is a consent too: a tick is bound to the inputs it was given for.
const STEP_TO_URL: Record<StepId, string> = {
  script: "script",
  image: "visual",
  voice: "voice",
  music: "music",
  subtitle: "subtitle",
  export: "export",
};
const URL_TO_STEP: Record<string, StepId> = Object.fromEntries(
  Object.entries(STEP_TO_URL).map(([step, url]) => [url, step as StepId]),
);


function SourcesSkeleton() {
  return (
    <PageWorkspace className="gap-6 p-6 lg:flex-row">
      <Skeleton className="h-10 lg:h-72 lg:w-48" />
      <div className="flex flex-1 flex-col gap-5">
        <Skeleton className="h-7 w-32" />
        <Skeleton className="h-10" />
        <Skeleton className="h-48" />
      </div>
      <Skeleton className="h-48 lg:w-72" />
    </PageWorkspace>
  );
}

export function CreateSourcesPage() {
  return (
    <Suspense fallback={<SourcesSkeleton />}>
      <SourcesPage />
    </Suspense>
  );
}

function SourcesPage() {
  const t = useT(messages);
  const router = useRouter();
  const search = useSearchParams();
  const restoreId = search.get("restore");
  const scriptId = search.get("script");
  const topicParam = search.get("topic");
  const itemsParam = search.get("items");
  const [itemsNote, setItemsNote] = useState<{ added: number; skipped: number } | null>(null);

  const draft = useLocalDraft<Params>({
    key: DRAFT_KEY,
    version: DRAFT_VERSION,
    initial: DEFAULT_PARAMS,
    validate: isParams,
  });
  const catalogue = useCatalogue();
  const form = useMemo(() => mergeDraft(draft.value, catalogue.data), [draft.value, catalogue.data]);
  const [preview, setPreview] = useState<{ key: string; seconds: number } | null>(null);
  const updateDraft = draft.set;
  // Payment approval is bound to a server signature and never recovered from a draft.
  const [approvals, setApprovals] = useState<Record<string, string>>({});
  const clearTicks = useCallback(() => setApprovals({}), []);
  const set = useCallback(
    (patch: Partial<Params>) => {
      clearTicks();
      updateDraft((current) => ({ ...mergeDraft(current, catalogue.data), ...patch }) as Params);
    },
    [updateDraft, catalogue.data, clearTicks],
  );

  const files = useLocalDraft<FileMetaMap>({ key: FILES_KEY, version: FILES_VERSION, initial: {}, validate: isFileMap });
  const activeStepRef = useRef<HTMLButtonElement>(null);
  const check = useCheck();
  const quoteCall = useQuote();
  // The live price of a paid source. Kept in memory only: a quote expires in minutes, so it is never part of the draft.
  const [quote, setQuote] = useState<{ out: QuoteOut; at: number } | null>(null);
  const [quoteNote, setQuoteNote] = useState<string | null>(null);
  const [quoteProblem, setQuoteProblem] = useState<string | null>(null);
  const quoteId = quote?.out.quote_id ?? null;
  // A saved setting changes the configuration that prices and admission read: the check runs again after each save.
  const [saveRev, setSaveRev] = useState(0);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(id);
  }, []);
  const sourceSig = `${String(form.video_source)}|${String(form.video_aspect)}`;
  const lastSource = useRef(sourceSig);
  useEffect(() => {
    if (lastSource.current === sourceSig) return;
    lastSource.current = sourceSig;
    // A quote is for one source and ratio: a change of either asks for the price again.
    setQuote(null);
    setQuoteNote(null);
  }, [sourceSig]);
  useEffect(() => {
    if (!quote) return;
    const wait = Math.max(0, quote.out.expires_at * 1000 - Date.now());
    const timer = window.setTimeout(() => {
      setQuote(null);
      setQuoteNote(t("quoteExpired"));
      clearTicks();
    }, wait);
    return () => window.clearTimeout(timer);
    // The timer belongs to the quote on screen; t and clearTicks are stable for the page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [quote]);
  const getQuote = () => {
    setQuoteProblem(null);
    const previous = quote?.out;
    quoteCall.mutate(form, {
      onSuccess: (out) => {
        setQuote({ out, at: Date.now() });
        clearTicks();
        setQuoteNote(previous && previous.usd_per_image !== out.usd_per_image ? t("priceChanged", { from: previous.text, to: out.text }) : null);
      },
      onError: (error) => setQuoteProblem(mutationErrorText(error)),
    });
  };
  const settings = useSettingPersist(() => {
    setSaveRev((n) => n + 1);
    clearTicks();
    if (quote) {
      setQuote(null);
      getQuote();
    }
  });
  const generate = useGenerateVideo();
  // The current step lives in the URL (?step=script|visual|voice|music|subtitle|export): a reload keeps it and links can open it.
  const stepParam = search.get("step");
  const step: StepId = (URL_TO_STEP[stepParam ?? ""] ?? "script");
  const setStep = useCallback(
    (next: StepId) => {
      const params = new URLSearchParams(search.toString());
      params.set("step", STEP_TO_URL[next]);
      router.replace(`?${params.toString()}`, { scroll: false });
    },
    [router, search],
  );
  // On a phone the rail scrolls: the active step is brought into view when the step changes.
  useEffect(() => {
    activeStepRef.current?.scrollIntoView?.({ inline: "nearest", block: "nearest" });
  }, [step]);
  const [checked, setChecked] = useState<{ out: CheckOut; key: string; source: Params["video_source"] } | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [restoreNote, setRestoreNote] = useState<string[]>([]);

  // Restore a finished run's settings once, when the link asks for it.
  const restored = useRestore(restoreId);
  const appliedRestore = useRef<string | null>(null);
  // A restore or a handed-over preset that would replace a draft with content asks first (an inline line, no dialog).
  type Pending = { patch: Partial<Params>; notes: string[] };
  const [pending, setPending] = useState<Pending | null>(null);
  const applyPending = useCallback(
    (next: Pending) => {
      set(next.patch);
      setRestoreNote(next.notes);
    },
    [set],
  );
  const hasContentNow = () => {
    const current = form;
    return String(current.video_subject ?? "").trim() !== "" || String(current.video_script ?? "").trim() !== "";
  };
  const restorePatch = (data: RestoreOut): Pending => {
    const picked = presetToDraftPatch(data.params as Record<string, unknown>);
    picked.video_subject = data.subject;
    picked.video_script = data.script;
    picked.video_terms = (data.terms ?? []).join(", ");
    return { patch: picked, notes: (data.cannot_restore ?? []).map((g: { reason: string }) => g.reason) };
  };
  useEffect(() => {
    if (!draft.loaded || !restored.data || appliedRestore.current === restored.data.task_id) return;
    appliedRestore.current = restored.data.task_id;
    // The restore answer is external (server) state: it is written once, here, when it arrives.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (hasContentNow()) setPending(restorePatch(restored.data));
    else applyPending(restorePatch(restored.data));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [restored.data, draft.loaded, draft.value, applyPending]);
  // A settings preset handed over from Settings ("Mở trong Tạo video"): read once, the key is removed at once.
  const handedOver = useRef(false);
  useEffect(() => {
    // Waits for the stored draft: the content check must see the loaded draft, not the empty first render.
    if (!draft.loaded || !catalogue.data?.sources.length || handedOver.current) return;
    handedOver.current = true;
    const raw = window.sessionStorage.getItem(PRESET_HANDOVER_KEY);
    if (!raw) return;
    window.sessionStorage.removeItem(PRESET_HANDOVER_KEY);
    try {
      const handed = JSON.parse(raw) as { params?: Record<string, unknown>; invalid?: { reason: string }[]; unknown?: unknown[] };
      const notes = (handed.invalid ?? []).map((item) => item.reason).filter(Boolean);
      if (handed.unknown?.length) notes.push(t("presetUnknown", { count: handed.unknown.length }));
      const next: Pending = { patch: presetToDraftPatch(handed.params ?? {}), notes };
      // eslint-disable-next-line react-hooks/set-state-in-effect -- external state (sessionStorage), written once
      if (hasContentNow()) setPending(next);
      else applyPending(next);
    } catch {
      // A damaged handover is ignored: the page opens with its own draft.
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft.loaded, draft.value, catalogue.data]);

  // A script handed over from the scripts page, and a topic in the link.
  useEffect(() => {
    if (!scriptId || !catalogue.data) return;
    const controller = new AbortController();
    unwrap(api.GET("/api/v1/studio/scripts/{script_id}", { params: { path: { script_id: scriptId } }, signal: controller.signal }))
      .then((record) => {
        const text = record.lines.map((line) => line.text).join("\n");
        set({ video_script: text, video_subject: String(record.topic || record.title || "") });
      })
      .catch((error: unknown) => { if (!controller.signal.aborted) setProblem(asApiError(error)); });
    return () => controller.abort();
  }, [scriptId, set, catalogue.data]);
  // Library files chosen on the library page: copied in as own files (materials), unknown ids are skipped with one line.
  useEffect(() => {
    const ids = parseItemIds(itemsParam);
    // No ref guard here: StrictMode runs the effect twice and the cleanup aborts the first run, so the second must start again.
    if (ids.length === 0) return;
    const controller = new AbortController();
    preloadLibraryItems(ids, controller.signal).then(({ uploads, skipped }) => {
      if (controller.signal.aborted) return;
      if (uploads.length > 0) {
        files.set((current) => {
          const next = { ...current };
          for (const r of uploads) next[r.id] = { name: r.original_name, url: r.media?.url ?? "", kind: (r.media?.kind ?? "file") as FileMeta["kind"] };
          return next;
        });
        updateDraft((current): Params => {
          const merged = mergeDraft(current, catalogue.data);
          const existing = Array.isArray(merged.video_materials) ? (merged.video_materials as string[]) : [];
          return { ...merged, video_source: "local", video_materials: [...existing, ...uploads.map((r) => r.id)] };
        });
      }
      setItemsNote({ added: uploads.length, skipped });
    });
    return () => controller.abort();
    // The link decides what is copied; the draft and files setters are stable for the page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [itemsParam]);
  const topicApplied = useRef(false);
  useEffect(() => {
    if (!topicParam || topicApplied.current) return;
    topicApplied.current = true;
    set({ video_subject: topicParam.slice(0, 500) });
  }, [topicParam, set]);

  // Check the inputs (debounced). A stale answer is ignored: the signature must match the current inputs and the quote.
  const debounced = useDebouncedValue(form, 500);
  const debouncedKey = JSON.stringify({ form: debounced, quoteId, saveRev });
  useEffect(() => {
    if (!catalogue.data?.sources.length || settings.busy) return;
    const key = debouncedKey;
    const input = JSON.parse(key) as { form: Params; quoteId: string | null };
    check.mutate(input, {
      onSuccess: (out) => setChecked({ out, key, source: input.form.video_source }),
      onError: () => setChecked(null),
    });
    // check is a stable mutation object; the key is the input.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedKey, catalogue.data, settings.busy]);

  const checkedOut = checked?.out;
  // What the last answer says about the picture source counts only while that source is still the chosen one.
  const sameSource = checked?.source === form.video_source;
  const problems = (checkedOut?.problems ?? []).filter((p) => sameSource || p.field !== "video_source");
  const counts = missingByStep(problems);
  const sourcesList = catalogue.data?.sources ?? [];
  const ticked = (consent: { flag: string; signature: string }) => approvals[consent.flag] === consent.signature;
  const consents = (checkedOut?.consents ?? []).filter((c) => sameSource || c.part !== "material");
  // The answer must be for the inputs on screen now (the debounce may still be running).
  const fresh = checked !== null && checked.key === JSON.stringify({ form, quoteId, saveRev });
  const canStart = !settings.busy && !quoteCall.isPending && Boolean(checkedOut?.ok) && fresh && consents.every(ticked);

  // First visit: if the default source is not set up, start on the first one that is (the list says what is missing).
  const defaulted = useRef(false);
  useEffect(() => {
    if (defaulted.current || !draft.loaded || draft.recovered || !catalogue.data?.sources.length) return;
    defaulted.current = true;
    const current = catalogue.data.sources.find((s) => s.id === form.video_source);
    if (current?.ready || form.video_source !== DEFAULT_PARAMS.video_source) return;
    const firstReady = catalogue.data.sources.find((s) => s.ready);
    if (firstReady) updateDraft((current) => current.video_source === DEFAULT_PARAMS.video_source
      ? { ...current, video_source: firstReady.id }
      : current);
  }, [catalogue.data, form.video_source, updateDraft, draft.loaded, draft.recovered]);

  const setOwnFile = (id: string | null, media: { name: string; url: string; kind: string } | null) => {
    if (id === null || media === null) return;
    files.set((current) => ({ ...current, [id]: { name: media.name, url: media.url, kind: media.kind as FileMeta["kind"] } }));
  };

  const [voiceMemory, setVoiceMemory] = useState(new Map<string, string>());
  const common: StepCommon = {
    voiceMemory, setVoiceMemory, saving: settings.busy,
    files,
    narrationSeconds: form.voice_mode === "tts" && preview?.key === narrationKey(narrationInputs(form)) ? preview.seconds : undefined,
    onDuration: setPreview,
    settingValues: settings.values,
    persist: settings.persist,
    persistError: settings.errorOf,
    form, set, catalogue: catalogue.data, idPrefix: "src",
  };

  const jumpTo = (field: string, target: StepId) => {
    setStep(target);
    requestAnimationFrame(() => document.getElementById(`src-${field}`)?.scrollIntoView?.({ block: "center" }));
  };

  const submit = () => {
    if (!checkedOut || !canStart) return;
    setProblem(null);
    // The tick is a {id, signature} pair; the server sets the confirm field itself, so confirm_* keys stay out of params.
    const body = {
      params: Object.fromEntries(
        Object.entries(buildParams(form)).filter(([k]) => !CONSENT_FLAG.test(k)),
      ) as never /* the generated type requires every confirm flag; the server validates the form */,
      signature: checkedOut.signature,
      quote_id: quoteId,
      consents: consents.filter(ticked).map((c) => ({ id: c.flag, signature: c.signature })),
    };
    generate.mutate(body, {
      onSuccess: (out) => {
        setQuote(null);
        draft.discard();
        router.push(`/queue?job=${encodeURIComponent(`classic:${out.task_id}`)}`);
      },
      onError: (error) => setProblem(asApiError(error)),
    });
  };

  const summary = summaryLines(
    form,
    catalogue.data,
    {
      noSubject: t("summaryNoSubject"),
      subject: (value) => t("summarySubject", { value }),
      source: (value) => t("summarySource", { value }),
      aspect: (value) => t("summaryAspect", { value }),
      subtitleOn: t("summarySubtitleOn"),
      subtitleOff: t("summarySubtitleOff"),
    },
    { "9:16": t("aspect916"), "16:9": t("aspect169"), "1:1": t("aspect11") },
  );
  const sourceLabel = catalogue.data?.sources.find((s) => s.id === form.video_source)?.label;
  const missing = problems.map((p) => ({
    id: p.field,
    text: p.field === "video_source" && sourceLabel ? `${sourceLabel}: ${p.message}` : p.message,
    step: stepOfProblem(p),
    link: p.link,
  }));

  // Notices: paid parts the old page used without a tick. Quiet text, no checkbox, never blocking.
  const notices = checkedOut?.notices ?? [];
  const noticeBlock = notices.length > 0 ? (
    <ul className="flex flex-col gap-1.5 text-xs text-muted-foreground" aria-label={t("noticesAria")}>
      {notices.map((n) => (
        <li key={`${n.provider}-${n.part}`}>
          <span className="font-medium text-secondary-foreground">{n.label}.</span> {n.sent} {n.cost}{n.estimate?.text ? ` ${n.estimate.text}` : ""}
        </li>
      ))}
    </ul>
  ) : null;

  // The price sits above the button, bound to the quote: the consents below are signed for it.
  const sourceReady = catalogue.data?.sources.find((s) => s.id === form.video_source)?.ready === true;
  const needsQuote = consents.some((c) => c.part === "material" && c.provider === form.video_source) || (problems.some((p) => p.field === "video_source") && sourceReady);
  const quoteBlock = needsQuote ? (
    <div className="flex flex-col gap-2 text-sm">
      {quote ? (
        <span>
          {t("quoteLine", { price: quote.out.text, time: new Date(quote.at).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" }), minutes: Math.floor((now - quote.at) / 60_000) })}
        </span>
      ) : (
        <span className="text-muted-foreground">{t("quoteNone")}</span>
      )}
      <div>
        <Button variant="secondary" size="sm" loading={quoteCall.isPending} onClick={getQuote}>
          {quote ? t("quoteAgain") : t("quoteGet")}
        </Button>
      </div>
      {quoteNote ? <span className="text-xs text-warning">{quoteNote}</span> : null}
      {quoteProblem ? <InlineAlert tone="danger" title={t("quoteFailed")}>{quoteProblem}</InlineAlert> : null}
    </div>
  ) : null;

  const consentBlock = consents.length > 0 || noticeBlock || quoteBlock ? (
    <div className="flex flex-col gap-3">
      {quoteBlock}
      {noticeBlock}
      {consents.map((c) => (
        <label key={c.flag} className="flex items-start gap-2">
          <Checkbox
            className="mt-0.5"
            checked={ticked(c)}
            onCheckedChange={(on) => setApprovals((previous) => {
              const next = { ...previous };
              if (on) next[c.flag] = c.signature;
              else delete next[c.flag];
              return next;
            })}
            aria-label={c.label}
          />
          <span>
            <span className="font-medium">{c.label}</span>
            <span className="block text-xs text-muted-foreground">{c.sent}</span>
            <span className="block text-xs text-muted-foreground">{c.cost}</span>
            {c.estimate?.text ? <span className="block text-xs text-muted-foreground">{c.estimate.text}</span> : null}
          </span>
        </label>
      ))}
    </div>
  ) : null;

  const problemBlock = problem ? (
    <InlineAlert tone="danger" title={problem.status === 402 ? t("paymentAgain") : t("startFailed")}>
      {problem.message}
      {problem.hint ? <span className="block text-muted-foreground">{problem.hint}</span> : null}
    </InlineAlert>
  ) : generate.isPending ? (
    <p className="flex items-center gap-2 text-xs text-muted-foreground" aria-live="polite">
      <Loader2 aria-hidden className="size-3.5 animate-spin" /> {t("queueing")}
    </p>
  ) : check.isError ? (
    <ErrorState title={t("checkFailed")} cause={mutationErrorText(check.error)} onRetry={() => setSaveRev((n) => n + 1)} />
  ) : null;

  const summaryProps = {
    made: summary.map((line) => <span key={line}>{line}</span>),
    missing: missing.map((item) => ({ id: item.id, text: item.text, href: item.link, onSelect: () => jumpTo(item.id, item.step) })),
    consent: consentBlock ?? undefined,
    note: restoreNote.length > 0 || problemBlock ? (
      <span className="flex flex-col gap-3">
        {restoreNote.length > 0 ? (
          <InlineAlert tone="info" title={t("restoreNoteTitle")}>
            <ul className="list-disc pl-4">{restoreNote.map((n) => <li key={n}>{n}</li>)}</ul>
          </InlineAlert>
        ) : null}
        {problemBlock}
      </span>
    ) : undefined,
    action: (
      <Button
        variant="primary"
        size="lg"
        disabled={!canStart || generate.isPending}
        loading={generate.isPending}
        onClick={submit}
        icon={<Clapperboard aria-hidden className="size-4" />}
      >
        {t("createVideo")}
      </Button>
    ),
  };

  const stepBody = (() => {
    switch (step) {
      case "script":
        return <StepScript common={common} />;
      case "image":
        return <StepImage common={common} sources={sourcesList} />;
      case "voice":
        return <StepVoice common={common} onOwnFile={setOwnFile} />;
      case "music":
        return <StepMusic common={common} onOwnFile={setOwnFile} />;
      case "subtitle":
        return <StepSubtitle common={common} />;
      case "export":
        return <StepExport common={common} />;
    }
  })();

  if (catalogue.isPending || !draft.loaded) return <SourcesSkeleton />;
  if (catalogue.isError) return (
    <PageWorkspace className="p-6">
      <ErrorState title={t("catalogueFailed")} onRetry={() => void catalogue.refetch()} />
    </PageWorkspace>
  );
  if (!sourcesList.length) return (
    <PageWorkspace className="p-6">
      <EmptyState title={t("catalogueEmpty")} action={<Button onClick={() => void catalogue.refetch()}>{t("retry")}</Button>} />
    </PageWorkspace>
  );

  return (
    <PageWorkspace>
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <nav aria-label={t("stepsAria")} className="relative shrink-0 border-b border-border lg:w-56 lg:border-b-0 lg:border-r lg:py-6">
          <ol className="flex gap-1 overflow-x-auto px-4 py-3 lg:flex-col lg:gap-0.5 lg:px-3 lg:py-0">
            {STEPS.map((id, index) => {
              const current = id === step;
              const gaps = counts[id];
              return (
                <li key={id} className="shrink-0">
                  <button
                    type="button"
                    aria-current={current ? "step" : undefined}
                    ref={current ? activeStepRef : undefined}
                    onClick={() => setStep(id)}
                    className={cn(
                      "flex w-full items-center gap-3 rounded-md px-3 py-2 text-left text-sm transition-colors",
                      current ? "bg-elevated font-medium text-foreground" : "text-muted-foreground hover:text-foreground",
                    )}
                  >
                    <span className={cn("font-mono text-xs", current ? "text-accent" : "text-muted-foreground")}>{index + 1}</span>
                    <span className="flex-1 whitespace-nowrap">{t(STEP_MESSAGE[id])}</span>
                    {gaps > 0 ? <span aria-label={t("stepMissing", { count: gaps })} className="size-1.5 rounded-full bg-warning" /> : null}
                  </button>
                </li>
              );
            })}
          </ol>
          <span aria-hidden className="pointer-events-none absolute inset-y-0 right-0 w-8 bg-gradient-to-l from-background to-transparent lg:hidden" />
        </nav>

        <div className="min-h-0 min-w-0 flex-1 overflow-y-auto px-4 pb-32 pt-6 sm:px-8 lg:pb-16">
          <div className={cn("mx-auto flex w-full flex-col gap-6", step === "subtitle" || step === "image" ? "max-w-6xl" : "max-w-3xl")}>
            <h2 className="text-lg font-semibold">{t(STEP_MESSAGE[step])}</h2>
            {pending ? (
              <InlineAlert tone="info" title={t("restoreAsk")}>
                <span className="flex flex-wrap gap-2">
                  <Button variant="secondary" size="sm" onClick={() => { applyPending(pending); setPending(null); }}>{t("restoreReplace")}</Button>
                  <Button variant="ghost" size="sm" onClick={() => setPending(null)}>{t("restoreKeep")}</Button>
                </span>
              </InlineAlert>
            ) : null}
            {itemsNote ? (
              <p className="text-xs text-muted-foreground" aria-live="polite">
                {itemsNote.added > 0 ? t("itemsAdded", { count: itemsNote.added }) : null}
                {itemsNote.added > 0 && itemsNote.skipped > 0 ? " " : null}
                {itemsNote.skipped > 0 ? t("itemsSkipped", { count: itemsNote.skipped }) : null}
              </p>
            ) : null}
            {draft.recovered ? (
              <InlineAlert tone="info" title={t("draftRecovered")}>
                <Button variant="ghost" size="sm" onClick={() => { clearTicks(); draft.discard(); }}>{t("draftDiscard")}</Button>
              </InlineAlert>
            ) : null}
            {stepBody}
          </div>
        </div>

        <aside className="min-w-0 border-t border-border px-4 pb-32 pt-6 sm:px-6 lg:w-80 lg:shrink-0 lg:overflow-y-auto lg:border-l lg:border-t-0 lg:py-6 lg:pb-6" aria-label={t("summaryAria")}>
          <CreateSummary {...summaryProps} />
        </aside>
      </div>
      <span className="sr-only">
        <Link href="/queue">{t("stepQueue")}</Link>
      </span>
    </PageWorkspace>
  );
}
