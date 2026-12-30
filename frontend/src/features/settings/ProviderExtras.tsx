"use client";
import { mutationErrorText } from "@/features/mutation-error";
import * as React from "react";
import { ChevronDown, ChevronUp, ExternalLink, Search } from "lucide-react";

import { Button, Checkbox, Input, Skeleton } from "@/components/ui";
import { useT } from "@/i18n";

import { actionMessages } from "./messages-actions";
import { useCancelLlmTest, useLlmTestJob, useLogin, useLoginAction, useModelList, useRunMusicCheck, useStartLlmTest } from "./api";
import { matchesQuery } from "./model";

/** Connection test of one LLM provider. Billed by the provider, so consent is asked for each test. */
export function LlmConnectionTest({ provider }: { provider: string }) {
  const t = useT(actionMessages);
  const [consent, setConsent] = React.useState(false);
  const [jobId, setJobId] = React.useState<string | null>(null);
  const start = useStartLlmTest();
  const job = useLlmTestJob(jobId);
  const cancel = useCancelLlmTest();
  const state = job.data?.state;
  const running = state === "running" || start.isPending;

  const result = (() => {
    if (!job.data) return null;
    if (state === "done") {
      if (job.data.ok) return { tone: "success", text: t("testOk") };
      const explained = (job.data as { explained?: { message: string; hint: string; detail: string } | null }).explained;
      return { tone: "danger", text: explained ? `${explained.message} ${explained.hint}` : job.data.message, detail: explained?.detail ?? "" };
    }
    if (state === "timeout") return { tone: "warning", text: t("testTimeout") };
    if (state === "cancelled") return { tone: "muted", text: t("testCancelled") };
    return null;
  })();

  return (
    <section aria-labelledby="llm-test-title" className="flex flex-col gap-3">
      <h3 id="llm-test-title" className="text-sm font-medium">{t("testTitle")}</h3>
      <label className="flex items-start gap-2 text-sm text-secondary-foreground">
        <Checkbox checked={consent} onCheckedChange={(v) => setConsent(v === true)} aria-describedby="llm-test-consent" />
        <span id="llm-test-consent">{t("testConsent")}</span>
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" disabled={!consent || running} loading={running}
          onClick={() => start.mutate(provider, { onSuccess: (started) => setJobId(started.id) })}>
          {running ? t("testRunning") : t("testRun")}
        </Button>
        {running && jobId ? (
          <Button variant="ghost" onClick={() => cancel.mutate(jobId)}>{t("testCancel")}</Button>
        ) : null}
      </div>
      {result ? (
        <p role="status" aria-live="polite" className={`text-sm ${result.tone === "success" ? "text-success" : result.tone === "danger" ? "text-danger" : result.tone === "warning" ? "text-warning" : "text-muted-foreground"}`}>
          {result.text}
          {state === "done" && job.data?.elapsed_seconds != null ? ` ${t("testSeconds", { seconds: job.data.elapsed_seconds })}` : null}
        </p>
      ) : null}
      {result && "detail" in result && result.detail ? (
        <details className="text-sm text-muted-foreground">
          <summary className="cursor-pointer">{t("testDetail")}</summary>
          <p className="mt-1 break-words text-xs">{result.detail}</p>
        </details>
      ) : null}
      {start.isError ? <p role="alert" className="text-sm text-danger">{mutationErrorText(start.error)}</p> : null}
    </section>
  );
}

/** Model list of a provider with search. The free input stays in the field next to it. */
export function ModelPicker({ provider, value, onChange, enabled, kind = "llm" }: { provider: string; value: string; onChange: (v: string) => void; enabled: boolean; kind?: "llm" | "image" }) {
  const t = useT(actionMessages);
  const [open, setOpen] = React.useState(false);
  const [q, setQ] = React.useState("");
  const list = useModelList(kind, provider, enabled && open);
  const models = list.data?.supported ? list.data.models : [];
  const visible = models.filter((m) => matchesQuery(m, q)).slice(0, 200);
  return (
    <div className="flex flex-col gap-2">
      <Button variant="secondary" size="sm" className="self-start" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        {open ? <ChevronUp className="size-4" aria-hidden /> : <ChevronDown className="size-4" aria-hidden />}
        {t("modelsTitle")}
      </Button>
      {open ? (
        <div className="flex flex-col gap-2 rounded-md border border-border p-2">
          {list.isPending && enabled ? <Skeleton className="h-24 w-full" /> : null}
          {list.data && !list.data.supported ? <p className={`text-sm ${list.data.error ? "text-danger" : "text-muted-foreground"}`}>{list.data.reason}</p> : null}
          {list.data?.supported ? (
            <>
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
                <Input aria-label={t("modelsSearch")} placeholder={t("modelsSearch")} value={q} onChange={(e) => setQ(e.target.value)} className="pl-8" />
              </div>
              <ul className="max-h-56 overflow-y-auto" aria-label={t("modelsTitle")}>
                {visible.length === 0 ? <li className="px-2 py-1 text-sm text-muted-foreground">{t("modelsEmpty")}</li> : null}
                {visible.map((m) => (
                  <li key={m}>
                    <button type="button" onClick={() => onChange(m)} aria-pressed={m === value}
                      className={`flex w-full rounded-sm px-2 py-1.5 text-left text-xs ${m === value ? "bg-accent-soft text-foreground" : "hover:bg-elevated"}`}>
                      {m}
                    </button>
                  </li>
                ))}
              </ul>
            </>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/** Account login (ChatGPT, Codex, Kimi): start, poll, cancel, disconnect. Tokens never reach the browser. */
export function LoginPanel({ provider, region }: { provider: string; region?: string }) {
  const t = useT(actionMessages);
  const status = useLogin(provider);
  const act = useLoginAction(provider, region);
  const data = status.data;
  if (status.isPending) return <Skeleton className="h-16 w-full" />;
  if (status.isError || !data) return <p role="alert" className="text-sm text-danger">{t("loginFailed")}</p>;
  return (
    <section aria-labelledby="login-title" className="flex flex-col gap-3">
      <h3 id="login-title" className="text-sm font-medium">{t("loginTitle")}</h3>
      <p className="text-sm text-secondary-foreground" aria-live="polite">
        {data.authorized || data.connected ? t("loginConnected") : t("loginNotConnected")}
        {data.account ? ` · ${data.account}` : ""}
      </p>
      {data.pending ? (
        <div className="flex flex-col gap-2 text-sm">
          <p className="text-muted-foreground">{t("loginPending")}</p>
          {data.user_code ? <p>{t("loginCode")}: <span className="text-foreground">{data.user_code}</span></p> : null}
          <div className="flex flex-wrap gap-2">
            {data.open_url ? (
              <a href={data.open_url} target="_blank" rel="noreferrer" className="inline-flex min-h-10 items-center gap-1 rounded-md px-3 text-sm text-foreground underline-offset-2 hover:underline">
                <ExternalLink className="size-4" aria-hidden />{t("loginOpen")}
              </a>
            ) : null}
            <Button variant="ghost" onClick={() => act.mutate("cancel")}>{t("loginCancel")}</Button>
            <Button variant="ghost" onClick={() => act.mutate("poll")}>{t("loginPoll")}</Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {!data.authorized ? <Button variant="secondary" loading={act.isPending} onClick={() => act.mutate("start")}>{t("loginStart")}</Button> : null}
          {data.connected || data.authorized ? <Button variant="ghost" onClick={() => act.mutate("disconnect")}>{t("loginDisconnect")}</Button> : null}
        </div>
      )}
      {data.message ? <p role="status" className={`text-sm ${data.level === "error" ? "text-danger" : data.level === "warning" ? "text-warning" : "text-success"}`}>{data.message}</p> : null}
      {data.error ? <p role="alert" className="text-sm text-danger">{data.error}</p> : null}
      {act.isError ? <p role="alert" className="text-sm text-danger">{mutationErrorText(act.error)}</p> : null}
    </section>
  );
}

/** Free check of a music service, next to its key. Same button and result line as the LLM test. */
export function MusicConnectionCheck({ check }: { check: string }) {
  const t = useT(actionMessages);
  const run = useRunMusicCheck();
  const result = run.data ? { ok: run.data.ok, text: run.data.message } : run.isError ? { ok: false, text: mutationErrorText(run.error) } : null;
  return (
    <section aria-labelledby={`music-check-${check}`} className="flex flex-col gap-3">
      <h3 id={`music-check-${check}`} className="text-sm font-medium">{t("testTitle")}</h3>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" disabled={run.isPending} loading={run.isPending} onClick={() => run.mutate(check)}>
          {t("checkRun")}
        </Button>
      </div>
      {result ? (
        <p role="status" aria-live="polite" className={`text-sm ${result.ok ? "text-success" : "text-danger"}`}>{result.text}</p>
      ) : null}
    </section>
  );
}
