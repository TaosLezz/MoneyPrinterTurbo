"use client";

import { mutationErrorText } from "@/features/mutation-error";
import { batchEngineOf, batchPrefillHref } from "@/features/batch/prefill";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Clapperboard, Library } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { MediaCard } from "@/components/ui/media";
import { Skeleton } from "@/components/ui/skeleton";
import type { Job } from "@/types/job";
import { SectionBoundary } from "@/components/layout/section-boundary";
import { useActiveJobs } from "@/hooks/use-jobs-summary";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { rememberProject } from "@/hooks/use-recent-projects";
import { ApiError } from "@/lib/api/errors";
import { formatPercent, formatRelative } from "@/lib/format";
import { writeDraft } from "@/lib/drafts";
import { useCreateOptions, usePlan, useQuick, useRecentProjects, type ProjectPage } from "./api";
import { NumberChips, StyleChip, VoiceChip } from "./chips";
import { LibraryOverview } from "./LibraryOverview";
import { Guide } from "./guide";
import { PlanLine } from "./plan-line";
import { OTHER_WAYS } from "./other-ways";
import { messages } from "./messages";
import { navLabel } from "@/components/layout/nav";
import { pick, useT } from "@/i18n";
import { usePreferences } from "@/stores/preferences";
import {
  DEFAULT_INPUT,
  DRAFT_KEY,
  DRAFT_VERSION,
  EXAMPLE_TOPICS,
  canStart,
  clampTopic,
  isCreateInput,
  isStartKey,
  looksLikeScript,
  scriptLines,
  showCounter,
  startKeyFor,
  styleLabel,
  topicFromScript,
  type CreateInput,
} from "./state";

const TOPIC_MAX = 300;

export function CreatePage() {
  const router = useRouter();
  const t = useT(messages);
  const draft = useLocalDraft<CreateInput>({
    key: DRAFT_KEY,
    version: DRAFT_VERSION,
    initial: DEFAULT_INPUT,
    validate: isCreateInput,
  });
  const [consent, setConsent] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [pasteOffer, setPasteOffer] = useState<string | null>(null);
  // The ref blocks a second click at once; the state re-renders the button.
  const inFlight = useRef(false);
  const [busy, setBusy] = useState(false);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const options = useCreateOptions();
  const styles = options.data ?? [];
  const current = styles.find((s) => s.style === draft.value.style);
  const maxCount = current?.home_max_count ?? 1;
  const count = Math.min(maxCount, Math.max(1, Math.trunc(draft.value.count)));
  const input = useMemo(() => ({ ...draft.value, count }), [draft.value, count]);
  const plan = usePlan(input, options.isSuccess);
  const quick = useQuick();
  const running = useActiveJobs();
  const recent = useRecentProjects();

  useEffect(() => {
    // Focus only on desktop; a phone should not open the keyboard by itself.
    if (window.matchMedia("(min-width: 768px)").matches) textRef.current?.focus();
  }, []);

  const labels = Object.fromEntries(styles.map((s) => [s.style, s.label]));
  const blocking = plan.data?.problems.length ?? 0;
  const needsConsent = Boolean(plan.data?.consent);
  const pending = quick.isPending || busy;
  const ready = canStart(input, blocking, pending) && (!needsConsent || consent);

  const patch = (next: Partial<CreateInput>) => draft.set((value) => ({ ...value, ...next }));

  async function start() {
    if (!ready || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setStartError(null);
    // Written to the draft at once (not after the debounce), so a reload mid-start keeps the same key.
    const { pending: previous, ...rest } = input;
    const next = startKeyFor(previous, input);
    writeDraft(window.localStorage, DRAFT_KEY, DRAFT_VERSION, { ...rest, pending: next });
    draft.set((value) => ({ ...value, pending: next }));
    try {
      const result = await quick.mutateAsync({ input: rest, consent, idempotencyKey: next.key });
      draft.set((value) => ({ ...value, pending: undefined }));
      if (result.project_id) {
        rememberProject({ id: result.project_id, name: input.topic.trim().slice(0, 60) });
        router.push(`/projects/${result.project_id}`);
      } else if (result.batch_id) {
        router.push(`/create/batch?id=${encodeURIComponent(result.batch_id)}`);
      } else {
        router.push(`/queue${result.job_ids[0] ? `?job=${encodeURIComponent(result.job_ids[0])}` : ""}`);
      }
    } catch (error) {
      // Several videos and no writer for the ideas: the batch page opens with the form filled in and one row per video.
      if (error instanceof ApiError && error.code === "ideas_needed") {
        draft.set((value) => ({ ...value, pending: undefined }));
        router.push(batchPrefillHref({
          topic: input.topic.trim(),
          count: input.count,
          seconds: input.seconds,
          ratio: input.ratio,
          engine: batchEngineOf(plan.data?.style ?? input.style),
        }));
        return;
      }
      // The key stays on the draft: a retry of the same request reuses it.
      setStartError(mutationErrorText(error));
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  function onPaste(text: string) {
    if (looksLikeScript(text)) setPasteOffer(text);
  }

  const topicLength = input.topic.length;

  return (
    <div className="mx-auto flex w-full max-w-[760px] flex-1 flex-col gap-8 px-4 pb-28 pt-8 sm:px-6 md:pt-12 2xl:max-w-[1040px]">
      <section aria-labelledby="ask" className="space-y-4">
        <h2 id="ask" className="text-2xl font-semibold tracking-tight">{t("ask")}</h2>
        <div className="overflow-hidden rounded-xl border border-border bg-surface shadow-sm focus-within:border-accent/60">
          <textarea
            ref={textRef}
            aria-label={t("topicLabel")}
            placeholder={t("topicPlaceholder")}
            value={input.topic}
            onChange={(event) => patch({ topic: clampTopic(event.target.value, TOPIC_MAX) })}
            onPaste={(event) => onPaste(event.clipboardData.getData("text"))}
            onKeyDown={(event) => {
              if (isStartKey(event)) {
                event.preventDefault();
                void start();
              }
            }}
            rows={3}
            className="block w-full resize-none bg-transparent px-4 pb-1 pt-4 text-base leading-6 outline-none placeholder:text-muted-foreground"
          />
          <div className="flex justify-end px-4 pb-2 text-xs">
            {showCounter(topicLength, TOPIC_MAX) ? (
              <span aria-live="polite" className="font-mono tabular-nums text-muted-foreground">
                {topicLength} / {TOPIC_MAX}
              </span>
            ) : null}
          </div>
          <div className="flex flex-wrap items-center gap-2 border-t border-border/70 bg-surface px-3 py-2.5 max-sm:sticky max-sm:bottom-0 max-sm:z-10">
            <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5">
              <StyleChip value={input.style} styles={styles} label={styleLabel(input.style, labels, t)} onChange={(style) => patch({ style })} />
              <NumberChips input={input} onChange={patch} maxCount={maxCount} maxSeconds={current?.seconds.max ?? 90} />
              <VoiceChip value={input.voice} onChange={(voice) => patch({ voice })} />
            </div>
            <Button
              variant="primary"
              size="lg"
              className="w-full max-sm:min-h-11 sm:w-auto"
              disabled={!ready}
              loading={pending}
              onClick={() => void start()}
              icon={<Clapperboard aria-hidden className="size-4" />}
            >
              {t("create")}
            </Button>
          </div>
        </div>
        {pasteOffer ? (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="text-muted-foreground">{t("pasteMany")}</span>
            <Button size="sm" variant="secondary" onClick={() => { patch({ script: pasteOffer, topic: topicFromScript(pasteOffer) }); setPasteOffer(null); }}>
              {t("useAsScript")}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setPasteOffer(null)}>{t("skip")}</Button>
          </div>
        ) : null}
        {input.script ? (
          <p className="text-sm text-muted-foreground">
            {t("scriptPasted", { count: scriptLines(input.script) })}{" "}
            <button type="button" className="text-accent underline-offset-4 hover:underline" onClick={() => patch({ script: "" })}>{t("removeScript")}</button>
          </p>
        ) : null}
        <SectionBoundary title={t("planTitle")}>
          <div aria-live="polite" className="min-h-6">
            <PlanLine
              plan={plan.data}
              pending={plan.isFetching}
              error={plan.isError && input.topic.trim() ? t("planError") : null}
              consent={consent}
              onConsent={setConsent}
              topicEmpty={!input.topic.trim()}
            />
          </div>
        </SectionBoundary>
        {startError ? <p role="alert" className="text-sm text-danger">{startError}</p> : null}
        {!input.topic.trim() ? (
          <div className="-mx-2 flex gap-1 overflow-x-auto [scrollbar-width:none] sm:flex-wrap">
            {EXAMPLE_TOPICS.map((topic) => (
              <button key={topic} type="button" onClick={() => patch({ topic: t(topic) })} className="shrink-0 rounded-md px-2 py-1 text-sm text-muted-foreground hover:bg-hover hover:text-foreground">
                {t(topic)}
              </button>
            ))}
          </div>
        ) : null}
      </section>

      <Guide firstVisit={recent.data?.projects.length === 0} stockReady={styles.some((s) => s.style === "stock" && s.state === "ready")} />

      <SectionBoundary title={t("running")}>
        <RunningSection jobs={running.data ?? []} />
      </SectionBoundary>

      <SectionBoundary title={t("recent")}>
        <RecentSection />
      </SectionBoundary>

      <SectionBoundary title={t("libraryTitle")}>
        <LibraryOverview />
      </SectionBoundary>

      <SectionBoundary title={t("otherWays")}>
        <OtherWays styles={styles} failed={options.isError} />
      </SectionBoundary>
    </div>
  );
}

/** At most three rows: title once, the stage, and a percentage only when the engine reports one. */
function RunningSection({ jobs }: { jobs: Job[] }) {
  const t = useT(messages);
  if (jobs.length === 0) return null;
  return (
    <section aria-labelledby="running" className="space-y-2">
      <div className="flex items-center justify-between">
        <h3 id="running" className="text-sm font-medium">{t("running")}</h3>
        <Link href="/queue" className="text-sm text-accent underline-offset-4 hover:underline">{t("seeQueue")}</Link>
      </div>
      <ul className="divide-y divide-border rounded-lg border border-border bg-surface">
        {jobs.slice(0, 3).map((job) => (
          <li key={job.id}>
            <Link href={`/queue?job=${encodeURIComponent(job.id)}`} className="flex items-center gap-3 px-3 py-2 text-sm hover:bg-hover">
              <span className="min-w-0 flex-1 truncate">{job.title}</span>
              <span className="hidden min-w-0 truncate text-xs text-muted-foreground sm:inline">
                {job.stage || (job.state === "queued" ? t("waiting") : t("processing"))}
              </span>
              {job.progress !== null ? (
                <span className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">{formatPercent(job.progress)}</span>
              ) : null}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** One row on wide screens, two by two on phones; the rest is one click away. */
const RECENT_GRID = "grid grid-cols-2 gap-x-4 gap-y-6 md:grid-cols-3 2xl:grid-cols-4";
const LAST_CARD = "md:max-2xl:hidden";

function RecentSection() {
  const t = useT(messages);
  const recent = useRecentProjects();
  const router = useRouter();
  const [now] = useState(() => Date.now());
  const locale = usePreferences((state) => state.locale);
  if (recent.isPending) {
    return (
      <section aria-busy="true" className="space-y-3">
        <h3 className="text-sm font-medium">{t("recent")}</h3>
        <ul aria-hidden className={RECENT_GRID}>
          {[0, 1, 2, 3].map((n) => (
            <li key={n} className={n === 3 ? LAST_CARD : undefined}>
              <Skeleton className="aspect-video w-full" />
              <Skeleton className="mt-2.5 h-4 w-2/3" />
              <Skeleton className="mt-2 h-3 w-1/3" />
            </li>
          ))}
        </ul>
      </section>
    );
  }
  if (recent.isError) {
    return <QuietLine title={t("recent")} text={t("recentError")} />;
  }
  const page: ProjectPage = recent.data;
  const jobs = page.projects;
  if (jobs.length === 0) {
    return <QuietLine title={t("recent")} text={t("recentEmpty")} />;
  }
  return (
    <section aria-labelledby="recent" className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 id="recent" className="text-sm font-medium">{t("recent")}</h3>
        <Link href="/projects" className="inline-flex min-h-10 items-center text-sm text-accent underline-offset-4 hover:underline">{t("seeAll")}</Link>
      </div>
      <ul className={RECENT_GRID}>
        {jobs.slice(0, 4).map((job, n) => {
          const projectId = job.project_id ?? job.id;
          const poster = job.outputs.find((m) => m.poster)?.poster ?? null;
          return (
            <li key={job.id} className={n === 3 ? LAST_CARD : undefined}>
              <MediaCard
                title={job.title}
                kind="video"
                poster={poster}
                note={job.created_at ? formatRelative(job.created_at, now, "s", locale) : null}
                onOpen={() => router.push(`/projects/${encodeURIComponent(projectId)}`)}
                openLabel={t("openProject", { title: job.title })}
              />
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function QuietLine({ title, text }: { title: string; text: string }) {
  return (
    <section aria-label={title} className="flex items-center gap-2 text-sm text-muted-foreground">
      <Library aria-hidden className="size-4" />
      {text}
    </section>
  );
}

/** Compact, secondary list. A status appears only when something is missing, with its reason. */
function OtherWays({ styles, failed }: { styles: { style: string; state: string; reason: string }[]; failed: boolean }) {
  const t = useT(messages);
  const locale = usePreferences((state) => state.locale);
  return (
    <section aria-labelledby="other" className="space-y-2">
      <h3 id="other" className="text-sm font-medium text-muted-foreground">{t("otherWays")}</h3>
      <ul className="grid gap-x-4 gap-y-1 sm:grid-cols-2">
        {OTHER_WAYS.map((way) => {
          const state = way.style ? styles.find((s) => s.style === way.style) : undefined;
          const note = failed ? "" : state && state.state !== "ready" ? state.reason : "";
          return (
            <li key={way.href}>
              <Link href={way.href} className="flex items-start gap-3 rounded-md px-2 py-2 hover:bg-hover">
                <way.icon aria-hidden className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                <span className="min-w-0 flex-1">
                  <span className="block text-sm">{navLabel(way, locale)}</span>
                  <span className="block text-xs text-muted-foreground">{pick(way.line, way.lineEn, locale)}</span>
                  {note ? (
                    <span className="mt-1 flex items-start gap-1.5 text-xs text-secondary-foreground">
                      <span aria-hidden className="mt-1.5 size-1 shrink-0 rounded-full bg-warning" />
                      {note}
                    </span>
                  ) : null}
                </span>
                <ArrowRight aria-hidden className="mt-1 size-3.5 shrink-0 text-muted-foreground" />
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
