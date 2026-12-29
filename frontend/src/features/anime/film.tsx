"use client";

import * as React from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { Clapperboard, Download, RotateCcw, Sparkles } from "lucide-react";

import { CreateFrame, type MissingItem } from "@/components/layout/create-frame";
import {
  Button,
  Checkbox,
  Disclosure,
  EmptyState,
  ErrorState,
  Input,
  InlineAlert,
  Label,
  RadioCards,
  SegmentedControl,
  Skeleton,
  Textarea,
} from "@/components/ui";
import { JobProgress, Thumbnail, VideoPlayer } from "@/components/ui/media";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { useCancelJob, useJob } from "@/lib/api/jobs";
import { useT } from "@/i18n";
import {
  localOf,
  useAnimeHistory,
  useAnimeOptions,
  useAnimeRun,
  usePlanResult,
  useStartPlan,
  useStartRender,
  type AnimeOptions,
  type AnimeRun,
  type Planner,
} from "./api";
import {
  briefProblem,
  errorText,
  hintOf,
  newKey,
  seedProblem,
  shotsProblem,
  SEED_DEFAULT,
  SEED_MAX,
  SEED_MIN,
  SHOTS,
} from "./logic";
import { HistoryList, useStateText, useWhen } from "./parts";
import { messages } from "./messages";

type PlannerId = "local" | "codex" | "manual";
type Draft = {
  brief: string;
  planner: PlannerId;
  shots: string[];
  seed: number;
  size: "standard" | "light";
};

const DRAFT_KEY = "anime.draft";
const DRAFT_VERSION = 1;
const EMPTY: Draft = {
  brief: "",
  planner: "local",
  shots: ["", "", ""],
  seed: SEED_DEFAULT,
  size: "standard",
};
const ACTIVE = ["queued", "running"];

function isDraft(value: unknown): value is Draft {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.brief === "string" &&
    ["local", "codex", "manual"].includes(v.planner as string) &&
    Array.isArray(v.shots) &&
    v.shots.length === SHOTS &&
    v.shots.every((s) => typeof s === "string") &&
    typeof v.seed === "number" &&
    (v.size === "standard" || v.size === "light")
  );
}

const PLANNER_NAMES: Record<string, "plannerLocal" | "plannerCodex" | "plannerManual"> = {
  local: "plannerLocal",
  codex: "plannerCodex",
  manual: "plannerManual",
};

function defaultPlanner(options: AnimeOptions | undefined): PlannerId {
  const local = options?.planners.find((p) => p.id === "local");
  return local && !local.ok ? "manual" : "local";
}

/** The film from a brief: write three scenes, check them, render. The scenes show only when needed. */
export function FilmMode() {
  const t = useT(messages);
  const stateText = useStateText();
  const when = useWhen();
  const options = useAnimeOptions();
  const history = useAnimeHistory();
  const draft = useLocalDraft<Draft>({
    key: DRAFT_KEY,
    version: DRAFT_VERSION,
    initial: EMPTY,
    validate: isDraft,
  });
  // First visit: the example story and the planner that works here, so the page is usable at once.
  const seeded = React.useRef(false);
  const example = options.data?.example;
  React.useEffect(() => {
    if (!options.data || seeded.current || draft.recovered) return;
    seeded.current = true;
    draft.set((d) => ({
      ...d,
      brief: d.brief || options.data.example,
      planner: d.brief ? d.planner : defaultPlanner(options.data),
    }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [example, draft.recovered]);
  const [planLocal, setPlanLocal] = React.useState<string | null>(null);
  const [consent, setConsent] = React.useState(false); // never stored: asked again for every run
  const [runId, setRunId] = React.useState<string | null>(null);
  const [viewLocal, setViewLocal] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const queryClient = useQueryClient();
  const startPlan = useStartPlan();
  const plan = usePlanResult(planLocal);
  const startRender = useStartRender();
  const job = useJob(runId);
  const cancel = useCancelJob();
  const runLocal = runId ? localOf(runId) : viewLocal;
  const finishedNow = job.data?.state === "done";
  const run = useAnimeRun(runLocal, Boolean(viewLocal) || finishedNow);

  const appliedPlan = React.useRef<string | null>(null);
  React.useEffect(() => {
    const shots = plan.data?.shots;
    if (!shots || appliedPlan.current === planLocal) return;
    appliedPlan.current = planLocal;
    draft.set((d) => ({ ...d, shots: [...shots] }));
    setNotice(t("shotsWrittenNotice"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan.data, planLocal]);

  const ready = options.data;
  const manual = draft.value.planner === "manual";
  const planner = ready?.planners.find((p) => p.id === draft.value.planner);
  const localPlanner = ready?.planners.find((p) => p.id === "local");
  const shotsVisible = manual || draft.value.shots.some((s) => s.trim().length > 0);
  const planBrief = briefProblem(draft.value.brief, t);
  const shotProblem = shotsProblem(draft.value.shots, t);
  const seedError = seedProblem(draft.value.seed, t);
  const planDisabledReason =
    planBrief ?? (draft.value.planner === "codex" && !consent ? t("writeShotsNeedConsent") : null);
  const renderDisabledReason = !ready?.can_render
    ? ready?.blocked_reason || ""
    : shotProblem !== null
      ? t("renderNeedShots")
      : seedError;
  const running = job.data && ACTIVE.includes(job.data.state) ? job.data : null;
  const finished = job.data?.state === "done" ? job.data : null;
  const finishedId = finished?.id ?? null;
  React.useEffect(() => {
    if (finishedId) void queryClient.invalidateQueries({ queryKey: ["anime", "history"] });
  }, [finishedId, queryClient]);
  const failed =
    job.data &&
    (job.data.state === "failed" ||
      job.data.state === "interrupted" ||
      job.data.state === "cancelled")
      ? job.data
      : null;
  const planRunning = Boolean(
    planLocal && plan.data?.job.state && ACTIVE.includes(plan.data.job.state),
  );

  function onPlan() {
    if (planDisabledReason) return;
    startPlan.mutate(
      {
        brief: draft.value.brief.trim(),
        planner: draft.value.planner === "codex" ? "codex" : "local",
        consent_chatgpt: consent,
        idempotency_key: newKey("anime-plan"),
      },
      {
        onSuccess: (j) => {
          setPlanLocal(localOf(j.id));
          setNotice(null);
        },
      },
    );
  }

  function onRender() {
    if (renderDisabledReason) return;
    startRender.mutate(
      {
        shots: draft.value.shots.map((s) => s.trim()),
        seed: draft.value.seed,
        size: draft.value.size,
        brief: draft.value.brief.trim(),
        idempotency_key: newKey("anime-run"),
      },
      {
        onSuccess: (j) => {
          setRunId(j.id);
          setViewLocal(null);
          setNotice(null);
        },
      },
    );
  }

  function reuseFilm(item: AnimeRun) {
    draft.set((d) => ({ ...d, shots: [...item.shots], seed: item.seed }));
    setNotice(t("reuseNotice"));
    setViewLocal(null);
    setRunId(null);
  }

  const shown: AnimeRun | undefined = finished || viewLocal ? run.data : undefined;
  const plannerHelp = {
    local: t("plannerLocalHelp"),
    codex: t("plannerCodexHelp"),
    manual: t("plannerManualHelp"),
  }[draft.value.planner];

  const shotsCount = draft.value.shots.filter((x) => x.trim().length >= 8).length;
  const madeLines = [
    t("madeFilm"),
    t("madeSize", { size: draft.value.size === "light" ? t("sizeLight") : t("sizeStandard") }),
  ];
  const missingItems: MissingItem[] = [];
  if (!draft.value.brief.trim())
    missingItems.push({
      id: "brief",
      text: t("writeShotsNeedBrief"),
      onSelect: () => document.getElementById("anime-brief")?.focus(),
    });
  if (shotsCount < SHOTS)
    missingItems.push({
      id: "shots",
      text: t("renderNeedShots"),
      onSelect: () => document.getElementById("anime-shots")?.scrollIntoView({ block: "center" }),
    });
  if (localPlanner && !localPlanner.ok && draft.value.planner === "local")
    missingItems.push({
      id: "ollama",
      text: localPlanner.reason,
      href: localPlanner.link || "/settings/llm",
    });
  if (ready && !ready.can_render)
    missingItems.push({ id: "setup", text: ready.blocked_reason, href: "/settings/studio" });
  return (
    <CreateFrame
      intro={t("introFilm")}
      alerts={<>{notice ? <InlineAlert tone="info">{notice}</InlineAlert> : null}</>}
      made={madeLines}
      missing={missingItems}
      action={
        <Button
          size="lg"
          variant="primary"
          onClick={onRender}
          disabled={Boolean(renderDisabledReason) || startRender.isPending}
          loading={startRender.isPending}
          icon={<Clapperboard className="size-4" aria-hidden />}
        >
          {t("renderFilm")}
        </Button>
      }
      note={renderDisabledReason && missingItems.length === 0 ? renderDisabledReason : undefined}
    >
      {running || failed || shown ? (
        <div className="flex flex-col gap-6 pb-2">
          <h2 className="text-foreground text-base font-medium">{t("resultHeading")}</h2>
          {running ? (
            <div className="flex flex-col gap-4">
              <JobProgress job={running} />
              <div>
                <Button
                  size="sm"
                  variant="danger"
                  disabled={cancel.isPending}
                  onClick={() => cancel.mutate(running.id)}
                >
                  {t("stop")}
                </Button>
              </div>
            </div>
          ) : null}
          {failed ? (
            <ErrorState
              title={failed.state === "cancelled" ? t("cancelledFilm") : t("failedFilm")}
              cause={failed.problem?.message}
              hint={failed.problem?.hint}
              onRetry={onRender}
            />
          ) : null}
          {shown && shown.job.outputs[0] ? (
            <div className="flex flex-col gap-5">
              <VideoPlayer
                media={shown.job.outputs[0]}
                label={t("filmTitle")}
                className="max-w-2xl"
              />
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  icon={<Download className="size-4" aria-hidden />}
                  onClick={() => window.open(shown.job.outputs[0].download, "_blank")}
                >
                  {t("filmDownload")}
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  icon={<RotateCcw className="size-4" aria-hidden />}
                  onClick={() => reuseFilm(shown)}
                >
                  {t("filmReuse")}
                </Button>
                <span className="text-muted-foreground text-xs tabular-nums">
                  {t("filmInfo", { seed: shown.seed, size: shown.size })}
                </span>
              </div>
              {shown.stills.length > 0 ? (
                <div>
                  <h3 className="text-foreground mb-2 text-sm font-medium">{t("stillsHeading")}</h3>
                  <ul className="grid grid-cols-3 gap-3">
                    {shown.stills.map((still, i) => (
                      <li key={still.url} className="flex flex-col gap-1">
                        <Thumbnail
                          src={still.url}
                          kind="image"
                          alt={t("stillLabel", { n: i + 1 })}
                          aspect={16 / 9}
                        />
                        <a
                          className="text-muted-foreground text-xs underline-offset-4 hover:underline"
                          href={still.download}
                        >
                          {t("stillDownload", { n: i + 1 })}
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}
          {!running && !failed && !shown ? (
            <EmptyState
              icon={<Clapperboard className="size-5" aria-hidden />}
              title={t("filmEmpty")}
              description={t("filmEmptyDesc")}
            />
          ) : null}

          <HistoryList
            heading={t("historyFilm")}
            emptyText={t("historyEmpty")}
            loading={history.isLoading}
            items={history.data?.map((item) => ({
              key: item.job.id,
              title: t("historyFilmItem", { count: item.shots.length }),
              when: when(item.job.created_at),
              state: stateText(item.job.state),
            }))}
            onOpen={(key) => {
              setViewLocal(localOf(key));
              setRunId(null);
            }}
          />
        </div>
      ) : null}
      <div id="anime-form" className="flex flex-col gap-6">
        <div className="flex flex-col gap-2">
          <Label htmlFor="anime-brief">{t("brief")}</Label>
          <Textarea
            id="anime-brief"
            rows={5}
            value={draft.value.brief}
            maxLength={1200}
            onChange={(e) => draft.set((d) => ({ ...d, brief: e.target.value }))}
            placeholder={t("briefPlaceholder")}
          />
        </div>

        <div className="flex flex-col gap-2">
          <RadioCards
            columns={1}
            label={t("plannerLabel")}
            value={draft.value.planner}
            onValueChange={(v) => draft.set((d) => ({ ...d, planner: v as PlannerId }))}
            options={(ready?.planners ?? []).map((p: Planner) => ({
              value: p.id,
              title: PLANNER_NAMES[p.id] ? t(PLANNER_NAMES[p.id]) : p.label,
              disabled: !p.ok,
            }))}
          />
          <p className="text-muted-foreground text-xs leading-5">{plannerHelp}</p>
          {localPlanner && !localPlanner.ok ? (
            <div className="text-warning flex flex-col gap-1 text-xs leading-5">
              <span>
                {t("plannerOffTitle")}: {localPlanner.reason}
              </span>
              <span className="text-muted-foreground">{t("plannerOffAction")}</span>
              <Link
                className="inline-flex min-h-10 w-fit items-center underline underline-offset-4"
                href={localPlanner.link || "/settings/llm"}
              >
                {t("openSettings")}
              </Link>
            </div>
          ) : null}
        </div>

        {!manual ? (
          <div className="flex flex-col gap-3">
            {draft.value.planner === "codex" ? (
              <label className="flex items-start gap-2 text-sm">
                <Checkbox
                  checked={consent}
                  onCheckedChange={(c) => setConsent(c === true)}
                  aria-label={t("consentAria")}
                />
                <span>{t("consentCodex")}</span>
              </label>
            ) : null}
            <div className="flex flex-col gap-2">
              <Button
                variant="secondary"
                onClick={onPlan}
                disabled={
                  Boolean(planDisabledReason) ||
                  startPlan.isPending ||
                  planRunning ||
                  planner?.ok === false
                }
                loading={startPlan.isPending || planRunning}
                icon={<Sparkles className="size-4" aria-hidden />}
              >
                {planRunning ? t("writing") : t("writeShots")}
              </Button>
              {planDisabledReason ? (
                <p className="text-muted-foreground text-xs">{planDisabledReason}</p>
              ) : null}
              {startPlan.error ? (
                <InlineAlert tone="danger" title={errorText(startPlan.error, t("genericError"))}>
                  {hintOf(startPlan.error)}
                </InlineAlert>
              ) : null}
            </div>
          </div>
        ) : null}

        {notice ? <InlineAlert tone="info">{notice}</InlineAlert> : null}
        {plan.isLoading && planLocal ? <Skeleton className="h-24 w-full" /> : null}
        {plan.data?.job.state === "failed" ? (
          <ErrorState
            title={t("failedPlan")}
            cause={plan.data.job.problem?.message}
            hint={plan.data.job.problem?.hint}
            onRetry={onPlan}
          />
        ) : null}

        {shotsVisible ? (
          <div className="flex flex-col gap-4">
            {draft.value.shots.map((shot, i) => (
              <div key={i} className="flex flex-col gap-2">
                <Label htmlFor={`anime-shot-${i}`}>{t("shotLabel", { n: i + 1 })}</Label>
                <Textarea
                  id={`anime-shot-${i}`}
                  rows={2}
                  value={shot}
                  maxLength={420}
                  invalid={shot.trim().length > 0 && shot.trim().length < 8}
                  onChange={(e) =>
                    draft.set((d) => ({
                      ...d,
                      shots: d.shots.map((s, j) => (j === i ? e.target.value : s)),
                    }))
                  }
                  placeholder={i === 0 || manual ? t("shotPlaceholder") : undefined}
                />
              </div>
            ))}
            <p className="text-muted-foreground text-xs leading-5">{t("shotsHint")}</p>
          </div>
        ) : (
          <p className="text-muted-foreground text-sm leading-6">{t("shotsHidden")}</p>
        )}

        <Disclosure title={t("customize")} description={t("customizeDesc")}>
          <div className="flex flex-col gap-5 pt-2">
            <div className="flex flex-col gap-2">
              <Label htmlFor="anime-seed">{t("seed")}</Label>
              <Input
                id="anime-seed"
                type="number"
                min={SEED_MIN}
                max={SEED_MAX}
                value={draft.value.seed}
                invalid={Boolean(seedError)}
                onChange={(e) => draft.set((d) => ({ ...d, seed: Number(e.target.value) }))}
                className="tabular-nums"
              />
              {seedError ? <p className="text-danger text-xs">{seedError}</p> : null}
            </div>
            <div className="flex flex-col gap-2">
              <SegmentedControl
                label={t("sizeLabel")}
                value={draft.value.size}
                onValueChange={(v) => draft.set((d) => ({ ...d, size: v as "standard" | "light" }))}
                options={(ready?.sizes ?? []).map((s) => ({ value: s.id, label: s.label }))}
              />
            </div>
          </div>
        </Disclosure>
      </div>
    </CreateFrame>
  );
}
