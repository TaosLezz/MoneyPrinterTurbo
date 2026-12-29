"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Clapperboard, Library } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { MediaCard } from "@/components/ui/media";
import type { Job } from "@/types/job";
import { SectionBoundary } from "@/components/layout/section-boundary";
import { useActiveJobs } from "@/hooks/use-jobs-summary";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { rememberProject } from "@/hooks/use-recent-projects";
import { ApiError } from "@/lib/api/errors";
import { formatPercent, formatRelative } from "@/lib/format";
import { writeDraft } from "@/lib/drafts";
import { cn } from "@/lib/utils/cn";
import { useCreateOptions, usePlan, useQuick, useRecentProjects, type ProjectPage } from "./api";
import { NumberChips, StyleChip, VoiceChip } from "./chips";
import { PlanLine } from "./plan-line";
import { OTHER_WAYS } from "./other-ways";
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
  showCounter,
  startKeyFor,
  styleLabel,
  type CreateInput,
} from "./state";

const TOPIC_MAX = 300;

export function CreatePage() {
  const router = useRouter();
  const draft = useLocalDraft<CreateInput>({
    key: DRAFT_KEY,
    version: DRAFT_VERSION,
    initial: DEFAULT_INPUT,
    validate: isCreateInput,
  });
  const input = draft.value;
  const [consent, setConsent] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [pasteOffer, setPasteOffer] = useState<string | null>(null);
  // The ref blocks a second click at once; the state re-renders the button.
  const inFlight = useRef(false);
  const [busy, setBusy] = useState(false);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const options = useCreateOptions();
  const plan = usePlan(input, options.isSuccess);
  const quick = useQuick();
  const running = useActiveJobs();

  useEffect(() => {
    // Focus only on desktop; a phone should not open the keyboard by itself.
    if (window.matchMedia("(min-width: 768px)").matches) textRef.current?.focus();
  }, []);

  const styles = options.data ?? [];
  const current = styles.find((s) => s.style === input.style);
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
      } else {
        router.push(`/queue${result.job_ids[0] ? `?job=${encodeURIComponent(result.job_ids[0])}` : ""}`);
      }
    } catch (error) {
      // The key stays on the draft: a retry of the same request reuses it.
      setStartError(error instanceof ApiError ? error.message : "Chưa tạo được video.");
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
        <h2 id="ask" className="text-2xl font-semibold tracking-tight">Hôm nay bạn muốn làm video gì?</h2>
        <div className="overflow-hidden rounded-xl border border-border bg-surface shadow-sm focus-within:border-accent/60">
          <textarea
            ref={textRef}
            aria-label="Chủ đề video"
            placeholder="Viết chủ đề, hoặc dán kịch bản có sẵn…"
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
              <StyleChip value={input.style} styles={styles} label={styleLabel(input.style, labels)} onChange={(style) => patch({ style })} />
              <NumberChips input={input} onChange={patch} maxCount={current?.max_count ?? 1} maxSeconds={current?.seconds.max ?? 90} />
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
              Tạo video
            </Button>
          </div>
        </div>
        {pasteOffer ? (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="text-muted-foreground">Bạn vừa dán nhiều dòng.</span>
            <Button size="sm" variant="secondary" onClick={() => { patch({ script: pasteOffer }); setPasteOffer(null); }}>
              Dùng làm kịch bản
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setPasteOffer(null)}>Bỏ qua</Button>
          </div>
        ) : null}
        {input.script ? (
          <p className="text-sm text-muted-foreground">
            Kịch bản đã dán: {input.script.split(/\r?\n/).filter(Boolean).length} dòng.{" "}
            <button type="button" className="text-accent underline-offset-4 hover:underline" onClick={() => patch({ script: "" })}>Bỏ kịch bản</button>
          </p>
        ) : null}
        <SectionBoundary title="Gợi ý cách dựng">
          <div aria-live="polite" className="min-h-6">
            <PlanLine
              plan={plan.data}
              pending={plan.isFetching}
              error={plan.isError && input.topic.trim() ? "Chưa tính được cách dựng. Thử lại sau." : null}
              consent={consent}
              onConsent={setConsent}
              topicEmpty={!input.topic.trim()}
            />
          </div>
        </SectionBoundary>
        {startError ? <p role="alert" className="text-sm text-danger">{startError}</p> : null}
        {!input.topic.trim() ? (
          <div className="flex flex-wrap gap-2">
            {EXAMPLE_TOPICS.map((topic) => (
              <button key={topic} type="button" onClick={() => patch({ topic })} className="rounded-md px-2 py-1 text-sm text-muted-foreground hover:bg-elevated hover:text-foreground">
                {topic}
              </button>
            ))}
          </div>
        ) : null}
      </section>

      <SectionBoundary title="Đang làm">
        <RunningSection jobs={running.data ?? []} />
      </SectionBoundary>

      <SectionBoundary title="Gần đây">
        <RecentSection />
      </SectionBoundary>

      <SectionBoundary title="Cách làm khác">
        <OtherWays styles={styles} failed={options.isError} />
      </SectionBoundary>
    </div>
  );
}

/** At most three rows: title once, the stage, and a percentage only when the engine reports one. */
function RunningSection({ jobs }: { jobs: Job[] }) {
  if (jobs.length === 0) return null;
  return (
    <section aria-labelledby="running" className="space-y-2">
      <div className="flex items-center justify-between">
        <h3 id="running" className="text-sm font-medium">Đang làm</h3>
        <Link href="/queue" className="text-sm text-accent underline-offset-4 hover:underline">Xem tất cả trong Hàng đợi</Link>
      </div>
      <ul className="divide-y divide-border rounded-lg border border-border bg-surface">
        {jobs.slice(0, 3).map((job) => (
          <li key={job.id}>
            <Link href={`/queue?job=${encodeURIComponent(job.id)}`} className="flex items-center gap-3 px-3 py-2 text-sm hover:bg-elevated/60">
              <span className="min-w-0 flex-1 truncate">{job.title}</span>
              <span className="hidden min-w-0 truncate text-xs text-muted-foreground sm:inline">
                {job.stage || (job.state === "queued" ? "Đang chờ" : "Đang xử lý")}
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

function RecentSection() {
  const recent = useRecentProjects();
  const router = useRouter();
  const [now] = useState(() => Date.now());
  if (recent.isPending) return null;
  if (recent.isError) {
    return <QuietLine title="Gần đây" text="Chưa đọc được danh sách dự án." />;
  }
  const page: ProjectPage = recent.data;
  const jobs = page.projects;
  if (jobs.length === 0) {
    return <QuietLine title="Gần đây" text="Chưa có dự án nào. Video bạn tạo sẽ hiện ở đây." />;
  }
  return (
    <section aria-labelledby="recent" className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 id="recent" className="text-sm font-medium">Gần đây</h3>
        <Link href="/projects" className="text-sm text-accent underline-offset-4 hover:underline">Xem tất cả</Link>
      </div>
      <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 2xl:grid-cols-4">
        {jobs.slice(0, 6).map((job) => {
          const projectId = job.project_id ?? job.id;
          const poster = job.outputs.find((m) => m.poster)?.poster ?? null;
          return (
            <li key={job.id}>
              <MediaCard
                title={job.title}
                kind="video"
                poster={poster}
                state={{ label: job.created_at ? formatRelative(job.created_at, now, "s") : "" }}
                onOpen={() => router.push(`/projects/${encodeURIComponent(projectId)}`)}
                openLabel={`Mở ${job.title}`}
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
  return (
    <section aria-labelledby="other" className="space-y-2">
      <h3 id="other" className="text-sm font-medium text-muted-foreground">Cách làm khác</h3>
      <ul className="grid gap-x-4 gap-y-1 sm:grid-cols-2">
        {OTHER_WAYS.map((way) => {
          const state = way.style ? styles.find((s) => s.style === way.style) : undefined;
          const note = way.style === null ? "Sắp có" : failed ? "" : state && state.state !== "ready" ? state.reason : "";
          return (
            <li key={way.href}>
              <Link href={way.href} className="flex items-start gap-3 rounded-md px-2 py-2 hover:bg-elevated/60">
                <way.icon aria-hidden className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                <span className="min-w-0 flex-1">
                  <span className="block text-sm">{way.label}</span>
                  <span className="block text-xs text-muted-foreground">{way.line}</span>
                  {note ? <span className={cn("mt-0.5 block text-xs", way.style === null ? "text-muted-foreground" : "text-warning")}>{note}</span> : null}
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
