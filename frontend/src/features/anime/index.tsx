"use client";

import * as React from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { Clapperboard, Download, RotateCcw } from "lucide-react";

import { Page, PageWorkspace } from "@/components/layout/page";
import { Button, Checkbox, Disclosure, EmptyState, ErrorState, Input, InlineAlert, Label, SegmentedControl, Skeleton, Textarea } from "@/components/ui";
import { JobProgress, Thumbnail, VideoPlayer } from "@/components/ui/media";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { useCancelJob, useJob } from "@/lib/api/jobs";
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
import { briefProblem, errorText, hintOf, newKey, seedProblem, shotsProblem, SEED_DEFAULT, SEED_MAX, SEED_MIN, SHOTS } from "./logic";

type PlannerId = "local" | "codex" | "manual";
type Draft = { brief: string; planner: PlannerId; shots: string[]; seed: number; size: "standard" | "light" };

const DRAFT_KEY = "anime.draft";
const DRAFT_VERSION = 1;
const EMPTY: Draft = { brief: "", planner: "local", shots: ["", "", ""], seed: SEED_DEFAULT, size: "standard" };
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

const PLANNER_HELP: Record<PlannerId, string> = {
  local: "Chạy trên máy này bằng Ollama. Không cần khóa API.",
  codex: "Gửi mô tả đến ChatGPT qua Codex. Có thể dùng hạn mức tài khoản.",
  manual: "Bạn tự viết mô tả từng cảnh bằng tiếng Anh.",
};

function defaultPlanner(options: AnimeOptions | undefined): PlannerId {
  const local = options?.planners.find((p) => p.id === "local");
  return local && !local.ok ? "manual" : "local";
}

export function AnimePage() {
  const options = useAnimeOptions();
  const history = useAnimeHistory();
  const draft = useLocalDraft<Draft>({ key: DRAFT_KEY, version: DRAFT_VERSION, initial: EMPTY, validate: isDraft });
  // First visit: the example brief and the planner that works here, so the page is usable at once.
  const seeded = React.useRef(false);
  React.useEffect(() => {
    if (!options.data || seeded.current || draft.recovered) return;
    seeded.current = true;
    draft.set((d) => ({
      ...d,
      brief: d.brief || options.data.example,
      planner: d.brief ? d.planner : defaultPlanner(options.data),
    }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [options.data, draft.recovered]);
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
    setNotice("Ba cảnh đã được viết. Hãy đọc lại và sửa trước khi dựng.");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan.data, planLocal]);

  const ready = options.data;
  const blocked = (ready?.readiness ?? []).filter((c) => !c.ok);
  const manual = draft.value.planner === "manual";
  const planBrief = briefProblem(draft.value.brief);
  const shotProblem = shotsProblem(draft.value.shots);
  const seedError = seedProblem(draft.value.seed);
  const planDisabledReason = planBrief ?? (draft.value.planner === "codex" && !consent ? "Bật ô đồng ý gửi mô tả đến ChatGPT trước." : null);
  const renderDisabledReason = !ready?.can_render ? ready?.blocked_reason || "Máy này chưa sẵn sàng dựng phim." : shotProblem ?? seedError;
  const running = job.data && ACTIVE.includes(job.data.state) ? job.data : null;
  const finished = job.data?.state === "done" ? job.data : null;
  const finishedId = finished?.id ?? null;
  React.useEffect(() => {
    if (finishedId) void queryClient.invalidateQueries({ queryKey: ["anime", "history"] });
  }, [finishedId, queryClient]);
  const failed = job.data && (job.data.state === "failed" || job.data.state === "interrupted" || job.data.state === "cancelled") ? job.data : null;

  function onPlan() {
    if (planDisabledReason) return;
    startPlan.mutate(
      { brief: draft.value.brief.trim(), planner: draft.value.planner === "codex" ? "codex" : "local", consent_chatgpt: consent, idempotency_key: newKey("anime-plan") },
      { onSuccess: (j) => { setPlanLocal(localOf(j.id)); setNotice(null); } },
    );
  }

  function onRender() {
    if (renderDisabledReason) return;
    startRender.mutate(
      { shots: draft.value.shots.map((s) => s.trim()), seed: draft.value.seed, size: draft.value.size, idempotency_key: newKey("anime-run") },
      { onSuccess: (j) => { setRunId(j.id); setViewLocal(null); setNotice(null); } },
    );
  }

  function reuseFilm(item: AnimeRun) {
    draft.set((d) => ({ ...d, shots: [...item.shots], seed: item.seed }));
    setNotice("Đã đưa cảnh và seed của phim này vào form. Sửa rồi dựng lại.");
    setViewLocal(null);
    setRunId(null);
  }

  const shown: AnimeRun | undefined = finished || viewLocal ? run.data : undefined;

  return (
    <PageWorkspace>
      <Page
        width="wide"
        intro="Viết một kịch bản, sửa ba cảnh rồi dựng một phim anime ngắn trên máy này."
        className="pb-24"
      >
        <div className="grid gap-8 lg:grid-cols-[minmax(0,440px)_minmax(0,1fr)] xl:gap-12">
          <section aria-labelledby="anime-form" className="flex min-w-0 flex-col gap-6">
            <h2 id="anime-form" className="sr-only">Kịch bản và cảnh</h2>
            <div className="flex flex-col gap-2">
              <Label htmlFor="anime-brief">Kịch bản</Label>
              <Textarea
                id="anime-brief"
                rows={5}
                value={draft.value.brief}
                maxLength={1200}
                onChange={(e) => draft.set((d) => ({ ...d, brief: e.target.value }))}
                placeholder="Mô tả nhân vật, nơi chốn và chuyện xảy ra"
              />
            </div>

            <div className="flex flex-col gap-2">
              <SegmentedControl
                size="sm"
                label="Cách viết ba cảnh"
                value={draft.value.planner}
                onValueChange={(v) => draft.set((d) => ({ ...d, planner: v as PlannerId }))}
                options={(ready?.planners ?? []).map((p: Planner) => ({ value: p.id, label: p.label, disabled: !p.ok }))}
                fullWidth
              />
              <p className="text-xs leading-5 text-muted-foreground">
                {ready?.planners.find((p) => p.id === draft.value.planner && !p.ok)?.reason || PLANNER_HELP[draft.value.planner]}
              </p>
            </div>
            {!manual ? (
              <div className="flex flex-col gap-3">
                {draft.value.planner === "codex" ? (
                  <label className="flex items-start gap-2 text-sm">
                    <Checkbox checked={consent} onCheckedChange={(c) => setConsent(c === true)} aria-label="Đồng ý gửi mô tả đến ChatGPT qua Codex" />
                    <span>Đồng ý gửi mô tả đến ChatGPT qua Codex. Ảnh và video vẫn dựng trên máy.</span>
                  </label>
                ) : null}
                <div className="flex flex-col gap-2">
                  <Button variant="secondary" onClick={onPlan} disabled={Boolean(planDisabledReason) || startPlan.isPending || Boolean(planLocal && plan.data?.job.state && ACTIVE.includes(plan.data.job.state))} loading={startPlan.isPending}>
                    Viết ba cảnh
                  </Button>
                  {planDisabledReason ? <p className="text-xs text-muted-foreground">{planDisabledReason}</p> : null}
                  {startPlan.error ? <InlineAlert tone="danger" title={errorText(startPlan.error)}>{hintOf(startPlan.error)}</InlineAlert> : null}
                </div>
              </div>
            ) : null}

            {notice ? <InlineAlert tone="info">{notice}</InlineAlert> : null}

            {plan.isLoading && planLocal ? <Skeleton className="h-24 w-full" /> : null}
            {plan.data?.job.state === "failed" ? (
              <ErrorState title="Chưa viết được ba cảnh" cause={plan.data.job.problem?.message} hint={plan.data.job.problem?.hint} onRetry={onPlan} />
            ) : null}

            <div className="flex flex-col gap-4">
              {draft.value.shots.map((shot, i) => (
                <div key={i} className="flex flex-col gap-2">
                  <Label htmlFor={`anime-shot-${i}`}>Cảnh {i + 1}</Label>
                  <Textarea
                    id={`anime-shot-${i}`}
                    rows={2}
                    value={shot}
                    maxLength={420}
                    invalid={shot.trim().length > 0 && shot.trim().length < 8}
                    onChange={(e) => draft.set((d) => ({ ...d, shots: d.shots.map((s, j) => (j === i ? e.target.value : s)) }))}
                    placeholder={i === 0 || manual ? "Mô tả bằng tiếng Anh: nhân vật, tóc, trang phục, hành động" : undefined}
                  />
                </div>
              ))}
              <p className="text-xs leading-5 text-muted-foreground">Giữ nguyên chi tiết tóc và trang phục khi nhân vật xuất hiện lại.</p>
            </div>

            <div className="flex flex-col gap-2 pt-2">
              {blocked.length > 0 ? (
                <InlineAlert tone="warning" title={ready?.blocked_reason}>
                  {blocked[0]?.action || "Kiểm tra máy trước khi dựng."}
                </InlineAlert>
              ) : null}
              <Button size="lg" onClick={onRender} disabled={Boolean(renderDisabledReason) || startRender.isPending} loading={startRender.isPending} icon={<Clapperboard className="size-4" aria-hidden />}>
                Dựng phim
              </Button>
              {renderDisabledReason && blocked.length === 0 ? <p className="text-xs text-muted-foreground">{renderDisabledReason}</p> : null}
              {startRender.error ? <InlineAlert tone="danger" title={errorText(startRender.error)}>{hintOf(startRender.error)}</InlineAlert> : null}
            </div>
            <Disclosure title="Tùy chỉnh thêm" description="Seed và độ phân giải. Mặc định đã phù hợp.">
              <div className="flex flex-col gap-5 pt-2">
                <div className="flex flex-col gap-2">
                  <Label htmlFor="anime-seed">Seed</Label>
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
                  {seedError ? <p className="text-xs text-danger">{seedError}</p> : null}
                </div>
                <div className="flex flex-col gap-2">
                  <SegmentedControl
                    label="Độ phân giải sinh ảnh"
                    value={draft.value.size}
                    onValueChange={(v) => draft.set((d) => ({ ...d, size: v as "standard" | "light" }))}
                    options={(ready?.sizes ?? []).map((s) => ({ value: s.id, label: s.label }))}
                  />
                </div>
              </div>
            </Disclosure>

          </section>

          <section aria-labelledby="anime-result" className="flex min-w-0 flex-col gap-6">
            <h2 id="anime-result" className="text-sm font-medium text-muted-foreground">Phim</h2>
            {running ? (
              <div className="flex flex-col gap-4">
                <JobProgress job={running} />
                <div>
                  <Button size="sm" variant="danger" disabled={cancel.isPending} onClick={() => cancel.mutate(running.id)}>Dừng</Button>
                </div>
              </div>
            ) : null}
            {failed ? (
              <ErrorState title={failed.state === "cancelled" ? "Đã dừng phim" : "Chưa dựng được phim"} cause={failed.problem?.message} hint={failed.problem?.hint} onRetry={onRender} />
            ) : null}
            {shown && shown.job.outputs[0] ? (
              <div className="flex flex-col gap-5">
                <VideoPlayer media={shown.job.outputs[0]} label="Phim anime" className="max-w-2xl" />
                <div className="flex flex-wrap items-center gap-2">
                  <Button variant="secondary" size="sm" icon={<Download className="size-4" aria-hidden />} onClick={() => window.open(shown.job.outputs[0].download, "_blank")}>
                    Tải phim MP4
                  </Button>
                  <Button variant="ghost" size="sm" icon={<RotateCcw className="size-4" aria-hidden />} onClick={() => reuseFilm(shown)}>
                    Sửa cảnh và dựng lại
                  </Button>
                  <span className="text-xs text-muted-foreground tabular-nums">Seed {shown.seed} · {shown.size}</span>
                </div>
                {shown.stills.length > 0 ? (
                  <div>
                    <h3 className="mb-2 text-sm font-medium">Ba ảnh gốc do AI vẽ</h3>
                    <ul className="grid grid-cols-3 gap-3">
                      {shown.stills.map((still, i) => (
                        <li key={still.url} className="flex flex-col gap-1">
                          <Thumbnail src={still.url} kind="image" alt={`Cảnh ${i + 1}`} aspect={16 / 9} />
                          <a className="text-xs text-muted-foreground underline-offset-4 hover:underline" href={still.download}>Tải ảnh {i + 1}</a>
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
                title="Phim sẽ hiện ở đây"
                description="Viết kịch bản, kiểm tra ba cảnh rồi bấm Dựng phim. Tiến trình hiện ngay tại đây."
              />
            ) : null}

            <div className="flex flex-col gap-3">
              <h3 className="text-sm font-medium">Phim đã dựng</h3>
              {history.isLoading ? <Skeleton className="h-16 w-full" /> : null}
              {history.data && history.data.length === 0 ? <p className="text-sm text-muted-foreground">Chưa có phim nào.</p> : null}
              {history.data && history.data.length > 0 ? (
                <ul className="flex flex-col divide-y divide-border rounded-lg border border-border">
                  {history.data.map((item) => (
                    <li key={item.job.id}>
                      <button
                        type="button"
                        className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
                        onClick={() => { setViewLocal(localOf(item.job.id)); setRunId(null); }}
                      >
                        <span className="truncate">{item.shots[0] ?? item.job.title}</span>
                        <span className="shrink-0 text-xs text-muted-foreground">{stateText(item.job.state)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          </section>
        </div>
        {options.isError ? <ErrorState title="Không đọc được cài đặt anime" cause={errorText(options.error)} onRetry={() => options.refetch()} /> : null}
        {ready && !ready.can_render ? (
          <p className="text-xs text-muted-foreground">
            Cần kiểm tra: <Link className="underline underline-offset-4" href="/settings/studio">Cài đặt studio</Link>
          </p>
        ) : null}
      </Page>
    </PageWorkspace>
  );
}

function stateText(state: string): string {
  switch (state) {
    case "done": return "Xong";
    case "running": return "Đang dựng";
    case "queued": return "Đang chờ";
    case "failed": return "Lỗi";
    case "cancelled": return "Đã dừng";
    case "interrupted": return "Bị ngắt";
    default: return "";
  }
}
