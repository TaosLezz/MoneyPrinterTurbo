"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Clapperboard, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { InlineAlert } from "@/components/ui/states";
import { Skeleton } from "@/components/ui/skeleton";
import { Checkbox } from "@/components/ui/checkbox";
import { PageWorkspace } from "@/components/layout/page";
import { CreateSummary } from "@/components/layout/create-frame";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { asApiError, type ApiError } from "@/lib/api/errors";
import { api, unwrap } from "@/lib/api/client";
import { cn } from "@/lib/utils/cn";
import { useCatalogue, useCheck, useGenerateVideo, useRestore, type TaskVideoRequest } from "./api";
import { StepExport, StepImage, StepMusic, StepScript, StepSubtitle, StepVoice, type StepCommon } from "./steps";
import {
  CONSENT_FLAG,
  DEFAULT_PARAMS,
  DRAFT_VERSION,
  STEPS,
  isParams,
  mergeDraft,
  missingByStep,
  stepOfProblem,
  summaryLines,
  type CheckOut,
  type Params,
  type StepId,
} from "./state";

const STEP_LABEL: Record<StepId, string> = {
  script: "Kịch bản",
  image: "Hình ảnh",
  voice: "Giọng đọc",
  music: "Nhạc",
  subtitle: "Phụ đề",
  export: "Xuất video",
};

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


export function CreateSourcesPage() {
  return (
    <Suspense fallback={<Skeleton className="m-6 h-96" />}>
      <SourcesPage />
    </Suspense>
  );
}

function SourcesPage() {
  const router = useRouter();
  const search = useSearchParams();
  const restoreId = search.get("restore");
  const scriptId = search.get("script");
  const topicParam = search.get("topic");

  const draft = useLocalDraft<Params>({
    key: "create-sources.draft",
    version: DRAFT_VERSION,
    initial: DEFAULT_PARAMS,
    validate: isParams,
  });
  const form = useMemo(() => mergeDraft(draft.value), [draft.value]);
  const set = useCallback(
    (patch: Partial<Params>) =>
      draft.set((current): Params => {
        const next = { ...mergeDraft(current), ...patch } as Params;
        // Any change to an input clears the consents: a tick is valid only for the exact inputs it was given for.
        // A tick itself (a consent flag in the patch) keeps the other ticks.
        const ticking = Object.keys(patch).some((key) => CONSENT_FLAG.test(key));
        if (!ticking) for (const key of Object.keys(next)) if (CONSENT_FLAG.test(key)) delete next[key];
        return next;
      }),
    [draft],
  );

  const catalogue = useCatalogue();
  const check = useCheck();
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
  const [checked, setChecked] = useState<{ out: CheckOut; key: string } | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [restoreNote, setRestoreNote] = useState<string[]>([]);

  // Restore a finished run's settings once, when the link asks for it.
  const restored = useRestore(restoreId);
  const appliedRestore = useRef<string | null>(null);
  useEffect(() => {
    if (!restored.data || appliedRestore.current === restored.data.task_id) return;
    appliedRestore.current = restored.data.task_id;
    const p = restored.data.params as Record<string, unknown>;
    const picked: Partial<Params> = {};
    for (const key of Object.keys(DEFAULT_PARAMS)) {
      if (p[key] !== undefined && p[key] !== null && !["custom_audio_file", "bgm_file", "video_materials"].includes(key)) {
        picked[key] = p[key] as Params[string];
      }
    }
    picked.video_subject = restored.data.subject;
    picked.video_script = restored.data.script;
    picked.video_terms = (restored.data.terms ?? []).join(", ");
    draft.set((current): Params => ({ ...mergeDraft(current), ...picked }) as Params);
    setRestoreNote((restored.data.cannot_restore ?? []).map((g: { reason: string }) => g.reason));
  }, [restored.data, draft]);

  // A script handed over from the scripts page, and a topic in the link.
  const loadedScript = useRef<string | null>(null);
  useEffect(() => {
    if (!scriptId || loadedScript.current === scriptId) return;
    loadedScript.current = scriptId;
    const controller = new AbortController();
    unwrap(api.GET("/api/v1/studio/scripts/{script_id}", { params: { path: { script_id: scriptId } }, signal: controller.signal }))
      .then((record) => {
        const text = record.lines.map((line) => line.text).join("\n");
        set({ video_script: text, video_subject: String(record.topic || record.title || "") });
      })
      .catch((error: unknown) => setProblem(asApiError(error)));
    return () => controller.abort();
  }, [scriptId, set]);
  const topicApplied = useRef(false);
  useEffect(() => {
    if (!topicParam || topicApplied.current) return;
    topicApplied.current = true;
    set({ video_subject: topicParam.slice(0, 500) });
  }, [topicParam, set]);

  // Check the inputs (debounced). A stale answer is ignored: the signature must match the current inputs.
  const debounced = useDebouncedValue(form, 500);
  const debouncedKey = JSON.stringify(debounced);
  useEffect(() => {
    if (!catalogue.data) return;
    const key = debouncedKey;
    check.mutate(JSON.parse(key) as Params, {
      onSuccess: (out) => setChecked({ out, key }),
      onError: () => setChecked(null),
    });
    // check is a stable mutation object; the key is the input.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedKey, catalogue.data]);

  const checkedOut = checked?.out;
  const counts = missingByStep(checkedOut?.problems);
  const sourcesList = catalogue.data?.sources ?? [];
  const ticked = (flag: string) => form[flag] === true;
  const consents = checkedOut?.consents ?? [];
  // The answer must be for the inputs on screen now (the debounce may still be running).
  const fresh = checked !== null && checked.key === JSON.stringify(form);
  const canStart = Boolean(checkedOut?.ok) && fresh && consents.every((c) => ticked(c.flag));

  // First visit: if the default source is not set up, start on the first one that is (the list says what is missing).
  const defaulted = useRef(false);
  useEffect(() => {
    if (defaulted.current || !catalogue.data) return;
    defaulted.current = true;
    const current = catalogue.data.sources.find((s) => s.id === form.video_source);
    if (current?.ready || form.video_source !== DEFAULT_PARAMS.video_source) return;
    const firstReady = catalogue.data.sources.find((s) => s.ready);
    if (firstReady) set({ video_source: firstReady.id });
  }, [catalogue.data, form.video_source, set]);

  const common: StepCommon = { form, set, catalogue: catalogue.data, idPrefix: "src", consents: consents.map((c) => ({ flag: c.flag, label: c.label, cost: c.cost, signature: c.signature })) };

  const jumpTo = (field: string, target: StepId) => {
    setStep(target);
    requestAnimationFrame(() => document.getElementById(`src-${field}`)?.querySelector("input,select,textarea,button")?.scrollIntoView?.({ block: "center" }));
  };

  const submit = () => {
    if (!checkedOut) return;
    setProblem(null);
    // The tick is a {id, signature} pair; the server sets the confirm field itself, so confirm_* keys stay out of params.
    const body = {
      params: Object.fromEntries(
        Object.entries(form).filter(([k, v]) => v !== null && v !== "" && !CONSENT_FLAG.test(k)),
      ) as TaskVideoRequest,
      signature: checkedOut.signature,
      consents: consents.filter((c) => ticked(c.flag)).map((c) => ({ id: c.flag, signature: c.signature })),
    };
    generate.mutate(body, {
      onSuccess: (out) => {
        draft.discard();
        router.push(`/queue?job=${encodeURIComponent(out.task_id)}`);
      },
      onError: (error) => setProblem(asApiError(error)),
    });
  };

  const summary = summaryLines(form, catalogue.data);
  const sourceLabel = catalogue.data?.sources.find((s) => s.id === form.video_source)?.label;
  const missing = (checkedOut?.problems ?? []).map((p) => ({
    id: p.field,
    text: p.field === "video_source" && sourceLabel ? `${sourceLabel}: ${p.message}` : p.message,
    step: stepOfProblem(p),
    link: p.link,
  }));

  // Notices: paid parts the old page used without a tick. Quiet text, no checkbox, never blocking.
  const notices = checkedOut?.notices ?? [];
  const noticeBlock = notices.length > 0 ? (
    <ul className="flex flex-col gap-1.5 text-xs text-muted-foreground" aria-label="Chi phí có thể phát sinh">
      {notices.map((n) => (
        <li key={`${n.provider}-${n.part}`}>
          <span className="font-medium text-secondary-foreground">{n.label}.</span> {n.sent} {n.cost}{n.estimate?.text ? ` ${n.estimate.text}` : ""}
        </li>
      ))}
    </ul>
  ) : null;

  const consentBlock = consents.length > 0 || noticeBlock ? (
    <div className="flex flex-col gap-3">
      {noticeBlock}
      {consents.map((c) => (
        <label key={c.flag} className="flex items-start gap-2">
          <Checkbox
            className="mt-0.5"
            checked={ticked(c.flag)}
            onCheckedChange={(on) => set({ [c.flag]: on === true })}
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
    <InlineAlert tone="danger" title={problem.status === 402 ? "Cần xác nhận lại" : "Chưa tạo được video"}>
      {problem.message}
      {problem.hint ? <span className="block text-muted-foreground">{problem.hint}</span> : null}
    </InlineAlert>
  ) : generate.isPending ? (
    <p className="flex items-center gap-2 text-xs text-muted-foreground" aria-live="polite">
      <Loader2 aria-hidden className="size-3.5 animate-spin" /> Đang đưa video vào hàng chờ…
    </p>
  ) : catalogue.isError ? (
    <p className="flex items-center gap-2 text-xs text-danger"><AlertTriangle aria-hidden className="size-3.5" /> Không tải được danh sách tùy chọn.</p>
  ) : null;

  const summaryProps = {
    made: summary.map((line) => <span key={line}>{line}</span>),
    missing: missing.map((item) => ({ id: item.id, text: item.text, href: item.link, onSelect: () => jumpTo(item.id, item.step) })),
    consent: consentBlock ?? undefined,
    note: restoreNote.length > 0 || problemBlock ? (
      <span className="flex flex-col gap-3">
        {restoreNote.length > 0 ? (
          <InlineAlert tone="info" title="Có vài thứ cần làm lại">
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
        Tạo video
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
        return <StepVoice common={common} />;
      case "music":
        return <StepMusic common={common} />;
      case "subtitle":
        return <StepSubtitle common={common} />;
      case "export":
        return <StepExport common={common} />;
    }
  })();

  if (catalogue.isPending) return <Skeleton className="m-6 h-96" />;

  return (
    <PageWorkspace>
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <nav aria-label="Các bước" className="shrink-0 border-b border-border lg:w-56 lg:border-b-0 lg:border-r lg:py-6">
          <ol className="flex gap-1 overflow-x-auto px-4 py-3 lg:flex-col lg:gap-0.5 lg:px-3 lg:py-0">
            {STEPS.map((id, index) => {
              const current = id === step;
              const gaps = counts[id];
              return (
                <li key={id} className="shrink-0">
                  <button
                    type="button"
                    aria-current={current ? "step" : undefined}
                    onClick={() => setStep(id)}
                    className={cn(
                      "flex w-full items-center gap-3 rounded-md px-3 py-2 text-left text-sm transition-colors",
                      current ? "bg-elevated font-medium text-foreground" : "text-muted-foreground hover:text-foreground",
                    )}
                  >
                    <span className={cn("font-mono text-xs", current ? "text-accent" : "text-muted-foreground")}>{index + 1}</span>
                    <span className="flex-1 whitespace-nowrap">{STEP_LABEL[id]}</span>
                    {gaps > 0 ? <span aria-label={`Còn ${gaps} mục`} className="size-1.5 rounded-full bg-warning" /> : null}
                  </button>
                </li>
              );
            })}
          </ol>
        </nav>

        <div className="min-h-0 min-w-0 flex-1 overflow-y-auto px-4 pb-32 pt-6 sm:px-8 lg:pb-16">
          <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
            <h2 className="text-lg font-semibold">{STEP_LABEL[step]}</h2>
            {draft.recovered ? (
              <InlineAlert tone="info" title="Đã khôi phục bản nháp">
                <Button variant="ghost" size="sm" onClick={draft.discard}>Bỏ bản nháp</Button>
              </InlineAlert>
            ) : null}
            {problem && !generate.isPending && checked === null ? (
              <InlineAlert tone="danger" title="Có lỗi">{problem.message}</InlineAlert>
            ) : null}
            {stepBody}
          </div>
        </div>

        <aside className="min-w-0 border-t border-border px-4 pb-32 pt-6 sm:px-6 lg:w-80 lg:shrink-0 lg:overflow-y-auto lg:border-l lg:border-t-0 lg:py-6 lg:pb-6" aria-label="Tóm tắt và tạo video">
          <CreateSummary {...summaryProps} />
        </aside>
      </div>
      <span className="sr-only">
        <Link href="/queue">Hàng chờ</Link>
      </span>
    </PageWorkspace>
  );
}
