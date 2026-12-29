"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Clapperboard } from "lucide-react";

import { CreateFrame } from "@/components/layout/create-frame";
import { Page } from "@/components/layout/page";
import { Button, Checkbox, InlineAlert, Skeleton } from "@/components/ui";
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
  const ready = readiness({ form, options: options.data as LocalOptions | undefined, consentGiven: consent, voiceLabel }, t);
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

  const alerts = (
    <>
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
    </>
  );

  return (
    <CreateFrame
      intro={t("description")}
      alerts={alerts}
      made={ready.made}
      missing={ready.missing}
      consent={consentText ? (
        <label className="flex items-start gap-2.5">
          <Checkbox className="mt-0.5" checked={consent} disabled={start.isPending} onCheckedChange={(on) => setConsent(on === true)} />
          <span>{consentText}</span>
        </label>
      ) : null}
      action={
        <Button
          variant="primary"
          size="lg"
          disabled={!ready.canStart || start.isPending}
          loading={start.isPending}
          onClick={() => void submit()}
          icon={<Clapperboard aria-hidden className="size-4" />}
        >
          {start.isPending ? t("creating") : t("create")}
        </Button>
      }
      note={t("draftKept")}
    >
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
    </CreateFrame>
  );
}
