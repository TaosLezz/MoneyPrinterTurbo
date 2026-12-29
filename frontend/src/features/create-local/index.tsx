"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Clapperboard, Loader2, RotateCcw } from "lucide-react";

import { Page } from "@/components/layout/page";
import { Button, InlineAlert, Panel, PanelHeader, Skeleton } from "@/components/ui";
import { api, unwrap } from "@/lib/api/client";
import { asApiError, type ApiError } from "@/lib/api/errors";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { useT } from "@/i18n";
import { useLocalOptions, useLocalSuggestions, useLocalVoices, useStartLocal, type RunStart } from "./api";
import { LocalFormFields, consentFor } from "./form";
import { LocalReport } from "./local-report";
import { messages } from "./messages";
import {
  AUTO_VOICE,
  DEFAULT_FORM,
  DRAFT_VERSION,
  buildStartBody,
  isLocalForm,
  newIdempotencyKey,
  readiness,
  type LocalForm,
  type LocalOptions,
} from "./state";

export function CreateLocalPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full" />}>
      <LocalPage />
    </Suspense>
  );
}

const INITIAL = DEFAULT_FORM;

function LocalPage() {
  const t = useT(messages);
  const router = useRouter();
  const params = useSearchParams();
  const runId = params.get("run");
  const scriptId = params.get("script");

  const draft = useLocalDraft<LocalForm>({
    key: "create-local.draft",
    version: DRAFT_VERSION,
    initial: INITIAL,
    validate: isLocalForm,
  });
  const form = draft.value;
  const patch = useCallback((next: Partial<LocalForm>) => draft.set((current) => ({ ...current, ...next })), [draft]);

  const options = useLocalOptions();
  const voices = useLocalVoices();
  const suggestions = useLocalSuggestions();

  // Consent and the key are per run: never in the draft, never in storage.
  const [consent, setConsent] = useState(false);
  const [apiKey, setApiKey] = useState("");
  const [started, setStarted] = useState<RunStart | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const idempotency = useRef<string>(newIdempotencyKey());
  const lastBody = useRef<ReturnType<typeof buildStartBody> | null>(null);
  const start = useStartLocal();

  // A script handed over from the scripts page fills the own-script mode once.
  const loadedScript = useRef<string | null>(null);
  useEffect(() => {
    if (!scriptId || loadedScript.current === scriptId) return;
    loadedScript.current = scriptId;
    const controller = new AbortController();
    unwrap(api.GET("/api/v1/studio/scripts/{script_id}", { params: { path: { script_id: scriptId } }, signal: controller.signal }))
      .then((record) => {
        const text = record.lines.map((line) => line.text).join("\n");
        draft.set((current) => ({ ...current, mode: "script", script: text, topic: current.topic || record.topic || record.title }));
      })
      .catch((error: unknown) => setProblem(asApiError(error)));
    return () => controller.abort();
    // draft.set is stable enough; the id is what matters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scriptId]);

  // A writer that is not ready (Ollama not running, no Codex) is not the default: pick the first ready one, once.
  const defaulted = useRef(false);
  useEffect(() => {
    if (defaulted.current || !options.data) return;
    defaulted.current = true;
    const current = options.data.writers.find((w) => w.id === form.writer);
    if (current?.ready) return;
    const firstReady = options.data.writers.find((w) => w.ready);
    if (firstReady) patch({ writer: firstReady.id as LocalForm["writer"] });
  }, [options.data, form.writer, patch]);

  const voiceLabel =
    form.voice === AUTO_VOICE
      ? t("voiceAuto")
      : (voices.data ?? []).find((voice) => voice.id === form.voice)?.name ?? form.voice;
  const ready = readiness({ form, options: options.data as LocalOptions | undefined, consentGiven: consent, voiceLabel });
  const consentText = form.mode === "ai" ? consentFor(form.writer, (options.data as LocalOptions | undefined)?.writers) : null;

  const submit = async () => {
    setProblem(null);
    const body = buildStartBody(form, apiKey, consent, idempotency.current);
    lastBody.current = body;
    try {
      const run = await start.mutateAsync(body);
      setStarted(run);
      setApiKey("");
      setConsent(false);
      idempotency.current = newIdempotencyKey();
      router.replace(`/create/local?run=${encodeURIComponent(run.run_id)}`, { scroll: false });
    } catch (error) {
      setProblem(asApiError(error));
    }
  };

  const again = () => {
    if (!lastBody.current) return;
    const body = { ...lastBody.current, fresh: true, idempotency_key: newIdempotencyKey() };
    idempotency.current = body.idempotency_key;
    lastBody.current = body;
    setProblem(null);
    start
      .mutateAsync(body)
      .then((run) => {
        setStarted(run);
        router.replace(`/create/local?run=${encodeURIComponent(run.run_id)}`, { scroll: false });
      })
      .catch((error: unknown) => setProblem(asApiError(error)));
  };

  if (runId) {
    return (
      <Page width="wide" intro={form.topic || undefined} actions={
        <Button variant="secondary" onClick={() => router.replace("/create/local", { scroll: false })}>
          {t("back")}
        </Button>
      }>
        <LocalReport runId={runId} onRerun={again} />
      </Page>
    );
  }

  return (
    <Page width="wide" intro={t("description")}>
      {started ? (
        <InlineAlert tone="success" title={t("started")}>
          <Link className="text-accent underline underline-offset-4" href={`/create/local?run=${encodeURIComponent(started.run_id)}`}>
            {started.topic}
          </Link>
        </InlineAlert>
      ) : null}
      {problem ? (
        <InlineAlert tone="danger" title={problem.status === 409 ? t("busy") : t("startFailed")}>
          {problem.message}
          {problem.hint ? <span className="block text-muted-foreground">{problem.hint}</span> : null}
        </InlineAlert>
      ) : null}
      {draft.recovered ? (
        <InlineAlert tone="info" title={t("draftRecovered")}>
          <Button variant="ghost" size="sm" onClick={draft.discard}>{t("draftDiscard")}</Button>
        </InlineAlert>
      ) : null}
      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_340px]">
        <LocalFormFields
          value={form}
          patch={patch}
          options={options.data as LocalOptions | undefined}
          voices={voices.data}
          suggestions={suggestions.data}
          consent={consent}
          onConsent={setConsent}
          apiKey={apiKey}
          onApiKey={setApiKey}
          disabled={start.isPending}
        />
        <aside className="lg:sticky lg:top-6 lg:self-start" aria-label={t("summaryTitle")}>
          <Panel className="flex flex-col gap-4">
            <PanelHeader title={t("summaryTitle")} />
            <div className="flex flex-col gap-4 px-4 pb-4">
            <ul className="flex flex-col gap-2 text-sm text-secondary-foreground">
              {ready.made.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
            {ready.missing.length > 0 ? (
              <div className="flex flex-col gap-2 border-t border-border pt-3 text-sm">
                <span className="text-muted-foreground">{t("missingTitle")}</span>
                <ul className="flex flex-col gap-1.5">
                  {ready.missing.map((item) => (
                    <li key={item.id}>
                      {item.text}
                      {item.href ? (
                        <>
                          {" "}
                          <Link className="text-accent underline underline-offset-4" href={item.href}>{t("openSettings")}</Link>
                        </>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {consentText ? (
              <label className="flex items-start gap-2 text-sm text-secondary-foreground">
                <input type="checkbox" className="mt-0.5 size-4 accent-[var(--accent)]" checked={consent} disabled={start.isPending}
                  onChange={(event) => setConsent(event.target.checked)} />
                <span>{consentText}</span>
              </label>
            ) : null}
            <div className="max-lg:fixed max-lg:inset-x-0 max-lg:bottom-0 max-lg:z-20 max-lg:border-t max-lg:border-border max-lg:bg-surface max-lg:p-3 max-lg:px-4">
              <Button
                variant="primary"
                size="lg"
                className="w-full"
                disabled={!ready.canStart || start.isPending}
                loading={start.isPending}
                onClick={() => void submit()}
                icon={<Clapperboard aria-hidden className="size-4" />}
              >
                {start.isPending ? t("creating") : t("create")}
              </Button>
            </div>
            {start.isPending ? (
              <p className="flex items-center gap-2 text-xs text-muted-foreground" aria-live="polite">
                <Loader2 aria-hidden className="size-3.5 animate-spin" /> {t("creating")}
              </p>
            ) : null}
            <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <RotateCcw aria-hidden className="size-3.5" /> {t("draftKept")}
            </p>
            </div>
          </Panel>
        </aside>
      </div>
    </Page>
  );
}
