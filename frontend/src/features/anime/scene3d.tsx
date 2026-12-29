"use client";

import * as React from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { Box, Download, Sparkles } from "lucide-react";

import { Button, Checkbox, Disclosure, EmptyState, ErrorState, InlineAlert, Label, SegmentedControl, Select, Textarea } from "@/components/ui";
import { JobProgress, VideoPlayer } from "@/components/ui/media";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { useCancelJob, useJob } from "@/lib/api/jobs";
import { useT } from "@/i18n";
import {
  localOf,
  useScene3DHistory,
  useScene3DOptions,
  useScene3DPlan,
  useScene3DPlanResult,
  useScene3DRender,
  useScene3DRun,
  type Scene3DOptions,
  type Scene3DPlan,
} from "./api";
import { errorText, hintOf, newKey } from "./logic";
import { HistoryList, percentOf, useStateText, useWhen } from "./parts";
import { messages } from "./messages";

type Source = "local" | "codex";
type Resolution = "full" | "preview";
type Draft = { brief: string; source: Source; resolution: Resolution; plan: Record<string, string> | null };

const DRAFT_KEY = "anime.scene3d.draft";
const DRAFT_VERSION = 1;
const BRIEF_MAX = 1200;
const ACTIVE = ["queued", "running"];
const EMPTY: Draft = { brief: "", source: "local", resolution: "full", plan: null };

function isDraft(value: unknown): value is Draft {
  if (!value || typeof value !== "object") return false;
  const v = value as Draft;
  return (
    typeof v.brief === "string" &&
    (v.source === "local" || v.source === "codex") &&
    (v.resolution === "full" || v.resolution === "preview") &&
    (v.plan === null || typeof v.plan === "object")
  );
}

/** Blender 3D bridge film: read a scene (locally or with ChatGPT), check each choice, render on this machine. */
export function Scene3DMode() {
  const t = useT(messages);
  const stateText = useStateText();
  const when = useWhen();
  const options = useScene3DOptions();
  const history = useScene3DHistory();
  const draft = useLocalDraft<Draft>({ key: DRAFT_KEY, version: DRAFT_VERSION, initial: EMPTY, validate: isDraft });
  const seeded = React.useRef(false);
  const example = options.data?.example;
  React.useEffect(() => {
    if (!options.data || seeded.current || draft.recovered) return;
    seeded.current = true;
    draft.set((d) => ({ ...d, brief: d.brief || options.data.example }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [example, draft.recovered]);

  const [consent, setConsent] = React.useState(false); // never stored: asked again for every run
  const [planLocal, setPlanLocal] = React.useState<string | null>(null);
  const [runId, setRunId] = React.useState<string | null>(null);
  const [viewLocal, setViewLocal] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  const queryClient = useQueryClient();
  const readPlan = useScene3DPlan();
  const planResult = useScene3DPlanResult(planLocal);
  const render = useScene3DRender();
  const job = useJob(runId);
  const cancel = useCancelJob();
  const runLocal = runId ? localOf(runId) : viewLocal;
  const finishedNow = job.data?.state === "done";
  const run = useScene3DRun(runLocal, Boolean(viewLocal) || finishedNow);

  // A finished ChatGPT plan is written into the draft once, so it survives a reload.
  const appliedPlan = React.useRef<string | null>(null);
  React.useEffect(() => {
    const plan = planResult.data?.plan;
    if (!plan || appliedPlan.current === planLocal) return;
    appliedPlan.current = planLocal;
    draft.set((d) => ({ ...d, plan: { ...plan.values } }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [planResult.data, planLocal]);

  const ready = options.data;
  const readiness = ready?.readiness ?? [];
  const failingCheck = readiness.find((c) => !c.ok);
  const planRunning = Boolean(planLocal && planResult.data?.job && ACTIVE.includes(planResult.data.job.state)) || readPlan.isPending;
  const planFailed = planResult.data?.job?.state === "failed" ? planResult.data.job : null;
  const briefTooLong = draft.value.brief.trim().length > BRIEF_MAX;
  const briefEmpty = draft.value.brief.trim().length === 0;
  const codexBlocked = draft.value.source === "codex" && ready !== undefined && !ready.codex_ready;

  const readDisabledReason =
    briefEmpty ? t("writeShotsNeedBrief") :
    briefTooLong ? t("s3BriefInvalid") :
    draft.value.source === "codex" && !consent ? t("writeShotsNeedConsent") :
    codexBlocked ? ready?.codex_reason || "" :
    null;

  const running = job.data && ACTIVE.includes(job.data.state) ? job.data : null;
  const failed = job.data && (job.data.state === "failed" || job.data.state === "interrupted" || job.data.state === "cancelled") ? job.data : null;
  const finished = job.data?.state === "done" ? job.data : null;
  React.useEffect(() => {
    if (finished) void queryClient.invalidateQueries({ queryKey: ["anime", "scene3d", "history"] });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [finished?.id]);
  const renderDisabledReason = !ready ? null : !ready.can_render ? ready.blocked_reason : !draft.value.plan ? t("s3PlanEmpty") : null;
  const shown = finished || viewLocal ? run.data : undefined;

  function onRead() {
    if (readDisabledReason) return;
    setError(null);
    readPlan.mutate(
      { brief: draft.value.brief.trim(), source: draft.value.source, consent_chatgpt: consent, idempotency_key: newKey("scene3d-plan") },
      {
        onSuccess: (result) => {
          const written = result.plan;
          if (written) {
            draft.set((d) => ({ ...d, plan: { ...written.values } }));
            setPlanLocal(null);
          } else if (result.job) {
            setPlanLocal(localOf(result.job.id));
          }
        },
        onError: (e) => setError(errorText(e, t("genericError"))),
      },
    );
  }

  function onRender() {
    if (renderDisabledReason || !draft.value.plan) return;
    render.mutate(
      { plan: draft.value.plan, resolution: draft.value.resolution, idempotency_key: newKey("scene3d-run") },
      { onSuccess: (j) => { setRunId(j.id); setViewLocal(null); }, onError: (e) => setError(errorText(e, t("genericError"))) },
    );
  }

  const plan = draft.value.plan;

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,440px)_minmax(0,1fr)] xl:gap-12">
      <section aria-label={t("s3Title")} className="flex min-w-0 flex-col gap-6">
        <div className="flex flex-col gap-2">
          <Label htmlFor="scene3d-brief">{t("s3Brief")}</Label>
          <Textarea
            id="scene3d-brief"
            rows={5}
            value={draft.value.brief}
            maxLength={BRIEF_MAX}
            onChange={(e) => draft.set((d) => ({ ...d, brief: e.target.value }))}
          />
          <p className="text-xs leading-5 text-muted-foreground">{t("s3BriefHelp")}</p>
        </div>

        <div className="flex flex-col gap-2">
          <SegmentedControl
            size="sm"
            label={t("s3Source")}
            value={draft.value.source}
            onValueChange={(v) => draft.set((d) => ({ ...d, source: v as Source }))}
            options={[
              { value: "local", label: t("s3SourceLocal") },
              { value: "codex", label: t("s3SourceCodex"), disabled: ready !== undefined && !ready.codex_ready },
            ]}
            fullWidth
          />
          <p className="text-xs leading-5 text-muted-foreground">
            {draft.value.source === "codex" ? t("s3SourceCodexHelp") : t("s3SourceLocalHelp")}
          </p>
          {codexBlocked && ready?.codex_reason ? <p className="text-xs text-warning">{ready.codex_reason}</p> : null}
        </div>

        <div className="flex flex-col gap-3">
          {draft.value.source === "codex" ? (
            <label className="flex items-start gap-2 text-sm">
              <Checkbox checked={consent} onCheckedChange={(c) => setConsent(c === true)} aria-label={t("s3ConsentAria")} />
              <span>{t("s3Consent")}</span>
            </label>
          ) : null}
          <Button
            variant="secondary"
            onClick={onRead}
            disabled={Boolean(readDisabledReason) || planRunning}
            loading={planRunning}
            icon={<Sparkles className="size-4" aria-hidden />}
          >
            {planRunning ? t("s3Reading") : draft.value.source === "codex" ? t("s3WriteCodex") : t("s3Read")}
          </Button>
          {readDisabledReason && !planRunning ? <p className="text-xs text-muted-foreground">{readDisabledReason}</p> : null}
          {planFailed ? <ErrorState title={t("s3Failed")} cause={planFailed.problem?.message} hint={planFailed.problem?.hint} onRetry={onRead} /> : null}
          {error ? <InlineAlert tone="danger" title={error}>{hintOf(readPlan.error)}</InlineAlert> : null}
        </div>

        <section aria-labelledby="scene3d-plan" className="flex flex-col gap-3 border-t border-border pt-5">
          <h3 id="scene3d-plan" className="text-base font-medium text-foreground">{t("s3PlanTitle")}</h3>
          {plan && ready ? (
            <dl className="grid grid-cols-[minmax(0,auto)_minmax(0,1fr)] gap-x-6 gap-y-2 text-sm">
              {ready.fields.map((field) => (
                <React.Fragment key={field.key}>
                  <dt className="text-muted-foreground">{field.label}</dt>
                  <dd>{field.options.find((o) => o.id === plan[field.key])?.label ?? plan[field.key]}</dd>
                </React.Fragment>
              ))}
            </dl>
          ) : (
            <p className="text-sm text-muted-foreground">{t("s3PlanEmpty")}</p>
          )}
          {plan && ready ? (
            <Disclosure title={t("s3Edit")} description={t("s3EditDesc")}>
              <div className="grid gap-4 pt-2 sm:grid-cols-2">
                {ready.fields.map((field) => (
                  <div key={field.key} className="flex flex-col gap-2">
                    <Label htmlFor={`scene3d-${field.key}`}>{field.label}</Label>
                    <Select
                      id={`scene3d-${field.key}`}
                      value={plan[field.key] ?? field.options[0]?.id ?? ""}
                      onValueChange={(v) => draft.set((d) => ({ ...d, plan: { ...(d.plan ?? {}), [field.key]: v } }))}
                      options={field.options.map((o) => ({ value: o.id, label: o.label }))}
                    />
                  </div>
                ))}
              </div>
            </Disclosure>
          ) : null}
        </section>

        <div className="flex flex-col gap-3 border-t border-border pt-5">
          <SegmentedControl
            label={t("s3Resolution")}
            value={draft.value.resolution}
            onValueChange={(v) => draft.set((d) => ({ ...d, resolution: v as Resolution }))}
            options={[{ value: "full", label: t("s3Full") }, { value: "preview", label: t("s3Preview") }]}
          />
          {ready && !ready.can_render && failingCheck ? (
            <InlineAlert tone="warning" title={t("s3Blocked")}>
              <span className="block">{failingCheck.reason}</span>
              {failingCheck.action ? <span className="block">{failingCheck.action}</span> : null}
            </InlineAlert>
          ) : null}
          <Button
            size="lg"
            variant="primary"
            onClick={onRender}
            disabled={Boolean(renderDisabledReason) || render.isPending || !ready?.can_render}
            loading={render.isPending}
            icon={<Box className="size-4" aria-hidden />}
          >
            {t("s3Render")}
          </Button>
          {renderDisabledReason && ready?.can_render ? <p className="text-xs text-muted-foreground">{renderDisabledReason}</p> : null}
          {ready && !ready.can_render ? (
            <p className="text-xs text-muted-foreground">
              <Link className="underline underline-offset-4" href="/settings/studio">{t("studioSettings")}</Link>
            </p>
          ) : null}
        </div>
      </section>

      <section aria-label={t("s3Film")} className="flex min-w-0 flex-col gap-6">
        <h2 className="text-base font-medium text-foreground">{t("s3Film")}</h2>
        {running ? (
          <div className="flex flex-col gap-4">
            <JobProgress job={running} />
            <p className="text-sm tabular-nums text-muted-foreground" aria-live="polite">
              {percentOf(running.progress) !== null ? t("s3Progress", { percent: percentOf(running.progress) ?? 0 }) : running.stage}
            </p>
            <div>
              <Button size="sm" variant="danger" disabled={cancel.isPending} onClick={() => cancel.mutate(running.id)}>{t("stop")}</Button>
            </div>
          </div>
        ) : null}
        {failed ? (
          <ErrorState title={failed.state === "cancelled" ? t("s3Cancelled") : t("s3Failed")} cause={failed.problem?.message} hint={failed.problem?.hint} onRetry={onRender} />
        ) : null}
        {shown && shown.job.outputs[0] ? (
          <div className="flex flex-col gap-5">
            <VideoPlayer media={shown.job.outputs[0]} label={t("s3Film")} className="max-w-2xl" />
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" size="sm" icon={<Download className="size-4" aria-hidden />} onClick={() => window.open(shown.job.outputs[0].download, "_blank")}>
                {t("s3Download")}
              </Button>
              <span className="text-xs text-muted-foreground">{shown.resolution}</span>
            </div>
            {shown.plan ? <PlanSummary plan={shown.plan} fields={ready?.fields ?? []} /> : null}
          </div>
        ) : null}
        {!running && !failed && !shown ? (
          <EmptyState icon={<Box className="size-5" aria-hidden />} title={t("s3EmptyTitle")} description={t("s3EmptyDesc")} />
        ) : null}

        <HistoryList
          heading={t("s3History")}
          emptyText={t("s3HistoryEmpty")}
          loading={history.isLoading}
          items={history.data?.map((item) => ({
            key: item.job.id,
            title: t("s3HistoryItem", { resolution: item.resolution }),
            when: when(item.job.created_at),
            state: stateText(item.job.state),
          }))}
          onOpen={(key) => { setViewLocal(localOf(key)); setRunId(null); }}
        />
      </section>
    </div>
  );
}

function PlanSummary({ plan, fields }: { plan: Scene3DPlan; fields: Scene3DOptions["fields"] }) {
  const t = useT(messages);
  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-foreground">{t("s3PlanTitle")}</h3>
      <dl className="grid grid-cols-[minmax(0,auto)_minmax(0,1fr)] gap-x-6 gap-y-1 text-sm">
        {fields.map((field) => (
          <React.Fragment key={field.key}>
            <dt className="text-muted-foreground">{field.label}</dt>
            <dd>{plan.rows.find((r) => r.key === field.key)?.value_label ?? ""}</dd>
          </React.Fragment>
        ))}
      </dl>
    </div>
  );
}
