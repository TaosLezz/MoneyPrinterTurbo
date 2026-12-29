"use client";

import * as React from "react";
import { Copy, Sparkles, Upload } from "lucide-react";

import { Page, PageWorkspace } from "@/components/layout/page";
import { Button, Checkbox, Disclosure, ErrorState, Field, Input, InlineAlert, Panel, RadioCards, Skeleton, type RadioCardOption } from "@/components/ui";
import { FileDrop, JobProgress, Thumbnail, VideoPlayer, type MediaRef } from "@/components/ui/media";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { useCancelJob } from "@/lib/api/jobs";
import { copyValue, COPY_LIMITS, CHOICE_NOTES, CHOICE_TITLES, firstAvailable, MOTIF_NAMES, MOVE_NAMES, PALETTE_NAMES, PHOTO_HINT, PHOTO_RULES, photoStillKept, framesDone, type CopyField } from "./logic";
import { resultIdOf, uploadPhoto, useAdJob, useProductHistory, useProductOptions, useProductResult, useStartAd, type ProductResult } from "./api";

type PhotoState = { id: string; media: MediaRef; at: number; name: string };
type Draft = {
  choice: string;
  name: CopyField;
  detail: CopyField;
  slogan: CopyField;
  photo: PhotoState | null;
};
const DRAFT_KEY = "product.draft";
const DRAFT_VERSION = 1;
const EMPTY: Draft = {
  choice: "director",
  name: { text: "", hidden: false },
  detail: { text: "", hidden: false },
  slogan: { text: "", hidden: false },
  photo: null,
};
const FRAME_TOTAL = 720;

function isCopy(v: unknown): v is CopyField {
  return !!v && typeof v === "object" && typeof (v as CopyField).text === "string" && typeof (v as CopyField).hidden === "boolean";
}

function isDraft(value: unknown): value is Draft {
  if (!value || typeof value !== "object") return false;
  const v = value as Draft;
  const photoOk = v.photo === null || (typeof v.photo?.id === "string" && typeof v.photo?.at === "number");
  return typeof v.choice === "string" && isCopy(v.name) && isCopy(v.detail) && isCopy(v.slogan) && photoOk;
}

export function ProductPage() {
  const options = useProductOptions();
  const history = useProductHistory();
  const draft = useLocalDraft<Draft>({ key: DRAFT_KEY, version: DRAFT_VERSION, initial: EMPTY, validate: isDraft });
  const [runId, setRunId] = React.useState<string | null>(null);
  const [resultId, setResultId] = React.useState<string | null>(null);
  const [reuseOf, setReuseOf] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [photoProgress, setPhotoProgress] = React.useState<number | null>(null);
  const start = useStartAd();
  const job = useAdJob(runId);
  const cancel = useCancelJob();
  const result = useProductResult(resultId ?? (job.data?.state === "done" ? resultIdOf(job.data) : null));
  const { photo } = draft.value;
  const [clock, setClock] = React.useState(() => Date.now());
  React.useEffect(() => {
    const id = setInterval(() => setClock(Date.now()), 60_000);
    return () => clearInterval(id);
  }, []);
  const stillKept = photo ? photoStillKept(photo.at, clock) : false;

  const choices: RadioCardOption[] = React.useMemo(() => {
    const data = options.data;
    if (!data) return [];
    return data.choices.map((c) => ({
      value: c.key,
      title: CHOICE_TITLES[c.key] ?? c.label,
      description: CHOICE_NOTES[c.key] ?? c.description,
      disabled: !c.available,
      disabledReason: c.available ? undefined : c.reason,
    }));
  }, [options.data]);

  const styleChoices: RadioCardOption[] = React.useMemo(
    () => (options.data?.styles ?? []).map((s) => ({ value: s.key, title: s.label, description: s.detail, disabled: false })),
    [options.data],
  );

  const current = job.data;
  const running = current?.state === "queued" || current?.state === "running";
  // Never start on a disabled style: the first one that works is used until the person picks another.
  const choice = options.data ? firstAvailable(options.data.choices, draft.value.choice) : draft.value.choice;
  const director = choice === "director";
  const directorBlocked = director && options.data?.choices.find((c) => c.key === "director")?.available === false;
  const blocked = !options.data?.can_start ? options.data?.blocked_reason : null;
  const canStart = Boolean(photo && stillKept) && !running && !blocked && !directorBlocked && !start.isPending;

  function run(extra: { reuse_of?: string | null } = {}) {
    if (!photo) return;
    setError(null);
    const key = `product-${Date.now()}`;
    start.mutate(
      {
        upload_id: photo.id,
        choice,
        name: copyValue(draft.value.name),
        detail: copyValue(draft.value.detail),
        slogan: copyValue(draft.value.slogan),
        reuse_of: extra.reuse_of ?? null,
        idempotency_key: key,
      },
      {
        onSuccess: (j) => {
          setRunId(j.id);
          setResultId(null);
          setReuseOf(null);
        },
        onError: (e) => setError(e instanceof Error ? e.message : "Không bắt đầu được. Thử lại sau."),
      },
    );
  }

  // The finished run's film is shown unless the person opened another one from the history.
  const finishedId = current?.state === "done" ? resultIdOf(current) : null;
  const shownId = resultId ?? finishedId;

  const shown: ProductResult | undefined = result.data;
  const frames = framesDone(current?.progress ?? null, FRAME_TOTAL);

  return (
    <PageWorkspace>
      <Page width="wide" intro="Một ảnh sản phẩm, bốn cảnh trong 12 giây. Video được dựng trên máy này.">
        {blocked ? <InlineAlert tone="warning" title="Chưa dựng được video">{blocked}</InlineAlert> : null}
        {photo && !stillKept ? (
          <InlineAlert tone="warning" title="Ảnh đã quá hạn giữ">Ảnh được giữ 48 giờ. Tải lại ảnh để tiếp tục.</InlineAlert>
        ) : null}
        {error ? <InlineAlert tone="danger" title="Không bắt đầu được">{error}</InlineAlert> : null}

        <div className="grid gap-8 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
          <section aria-labelledby="product-input" className="flex min-w-0 flex-col gap-6">
            <h2 id="product-input" className="text-base font-medium">Ảnh và nội dung</h2>
            <div className="flex flex-col gap-3">
              {photo && stillKept ? (
                <div className="flex items-center gap-3">
                  <Thumbnail src={photo.media.poster ?? photo.media.url} kind="image" alt={photo.name} aspect={1} className="size-20 rounded-md" />
                  <div className="flex min-w-0 flex-col gap-1">
                    <span className="truncate text-sm">{photo.name}</span>
                    <Button size="sm" variant="ghost" onClick={() => draft.set((d) => ({ ...d, photo: null }))}>Đổi ảnh</Button>
                  </div>
                </div>
              ) : (
                <FileDrop
                  label="Ảnh sản phẩm"
                  rules={PHOTO_RULES}
                  hint={PHOTO_HINT}
                  upload={async (file, opts) => {
                    setPhotoProgress(0);
                    const record = await uploadPhoto(file, { ...opts, onProgress: (p) => { setPhotoProgress(p.fraction); opts.onProgress(p); } });
                    setPhotoProgress(null);
                    draft.set((d) => ({ ...d, photo: { id: record.id, media: record.media, at: Date.now(), name: record.original_name } }));
                    return record.media;
                  }}
                />
              )}
              {photoProgress !== null ? <span className="text-xs text-muted-foreground">Đang tải ảnh…</span> : null}
            </div>

            <div className="flex flex-col gap-3">
              <h3 className="text-sm font-medium">Phong cách</h3>
              {options.isPending ? <Skeleton className="h-24" /> : null}
              {options.isError ? <ErrorState title="Không tải được phong cách" onRetry={() => options.refetch()} /> : null}
              {options.data ? (
                <>
                  <RadioCards label="Phong cách quảng cáo" value={choice} onValueChange={(v) => draft.set((d) => ({ ...d, choice: v }))} options={choices} columns={2} />
                  <Disclosure title="Chọn một mẫu cố định">
                    <RadioCards label="Mẫu có sẵn" value={styleChoices.some((s) => s.value === choice) ? choice : ""} onValueChange={(v) => draft.set((d) => ({ ...d, choice: v }))} options={styleChoices} columns={2} />
                  </Disclosure>
                </>
              ) : null}
            </div>

            <div className="flex flex-col gap-4">
              <h3 className="text-sm font-medium">Chữ trên video</h3>
              <p className="text-sm text-muted-foreground">Để trống để AI viết. Chọn &quot;Ẩn&quot; để bỏ dòng đó khỏi video. Kiểm tra nội dung trước khi đăng.</p>
              <CopyInput id="product-name" label="Tên sản phẩm hoặc thương hiệu" max={COPY_LIMITS.name} value={draft.value.name} onChange={(v) => draft.set((d) => ({ ...d, name: v }))} />
              <CopyInput id="product-detail" label="Chữ ở cảnh cận" max={COPY_LIMITS.detail} value={draft.value.detail} onChange={(v) => draft.set((d) => ({ ...d, detail: v }))} />
              <CopyInput id="product-slogan" label="Câu kết" max={COPY_LIMITS.slogan} value={draft.value.slogan} onChange={(v) => draft.set((d) => ({ ...d, slogan: v }))} />
            </div>

            <div className="flex flex-wrap items-center gap-3 border-t border-border pt-5">
              <Button variant="primary" icon={<Sparkles className="size-4" />} disabled={!canStart} onClick={() => run()}>
                Tạo quảng cáo
              </Button>
              {!photo ? <span className="text-sm text-muted-foreground">Tải ảnh sản phẩm trước.</span> : null}
              {directorBlocked ? <span className="text-sm text-muted-foreground">AI Art Director cần Ollama. Chọn Tự động để tiếp tục.</span> : null}
            </div>
          </section>

          <section aria-labelledby="product-result" className="flex min-w-0 flex-col gap-4">
            <h2 id="product-result" className="text-base font-medium">Video</h2>
            {!current && !shown ? (
              photo && stillKept ? (
                <div className="flex flex-col gap-2">
                  <div className="relative w-full max-w-xs overflow-hidden rounded-md border border-border bg-elevated" style={{ aspectRatio: "9 / 16" }}>
                    <Thumbnail src={photo.media.poster ?? photo.media.url} kind="image" alt={`Ảnh ${photo.name}`} aspect={9 / 16} className="size-full object-contain" />
                  </div>
                  <span className="text-xs text-muted-foreground">Khung video 9:16. Bấm Tạo quảng cáo để dựng 12 giây.</span>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">Video sẽ hiện ở đây sau khi tải ảnh và bấm Tạo quảng cáo.</p>
              )
            ) : null}
            {running && current ? (
              <Panel className="flex flex-col gap-3 p-4">
                <JobProgress job={current} />
                <p className="text-sm tabular-nums text-muted-foreground" aria-live="polite">
                  {frames !== null ? `Khung hình ${frames} / ${FRAME_TOTAL}` : "Đang chuẩn bị khung hình"}
                </p>
                <div>
                  <Button size="sm" variant="danger" disabled={cancel.isPending} onClick={() => cancel.mutate(current.id)}>Dừng</Button>
                </div>
              </Panel>
            ) : null}
            {current?.state === "failed" && current.problem ? (
              <InlineAlert tone="danger" title={current.problem.message}>{current.problem.hint}</InlineAlert>
            ) : null}
            {result.isPending && shownId ? <Skeleton className="aspect-[9/16] max-w-xs" /> : null}
            {shown ? (
              <Panel className="flex flex-col gap-4 p-4">
                {shown.video ? <VideoPlayer media={shown.video} label={shown.style_label} className="max-w-xs" /> : null}
                <div className="flex flex-col gap-1 text-sm">
                  <span className="font-medium">{shown.style_label}</span>
                  <span className="text-muted-foreground">{shown.selection}</span>
                </div>
                {shown.direction ? (
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                    <dt className="text-muted-foreground">Bảng màu</dt>
                    <dd>{PALETTE_NAMES[shown.direction.palette] ?? shown.direction.palette}</dd>
                    <dt className="text-muted-foreground">Hình tiết tấu</dt>
                    <dd>{MOTIF_NAMES[shown.direction.motif] ?? shown.direction.motif}</dd>
                    {shown.direction.shots.map((s) => (
                      <React.Fragment key={s.shot}>
                        <dt className="text-muted-foreground">Cảnh {s.shot}</dt>
                        <dd className="tabular-nums">{MOVE_NAMES[s.move] ?? s.move} · {s.focus_x}% ngang, {s.focus_y}% dọc</dd>
                      </React.Fragment>
                    ))}
                  </dl>
                ) : null}
                <div className="flex flex-wrap gap-2">
                  {shown.video ? <a className="text-sm underline" href={shown.video.download}>Tải MP4</a> : null}
                  <Button size="sm" variant="secondary" icon={<Copy className="size-4" />} disabled={!stillKept || running || start.isPending} onClick={() => { setReuseOf(shown.id); run({ reuse_of: shown.id }); }}>
                    Tạo bản khác
                  </Button>
                </div>
              </Panel>
            ) : null}
            {reuseOf ? <span className="sr-only">Đang tạo bản khác từ cùng ảnh</span> : null}
          </section>
        </div>

        <section aria-labelledby="product-history" className="flex flex-col gap-3 border-t border-border pt-6">
          <h2 id="product-history" className="text-base font-medium">Các video đã tạo</h2>
          {history.isPending ? <Skeleton className="h-16" /> : null}
          {history.isError ? <ErrorState title="Không tải được lịch sử" onRetry={() => history.refetch()} /> : null}
          {history.data?.length === 0 ? <p className="text-sm text-muted-foreground">Chưa có video nào.</p> : null}
          <ul className="flex flex-col divide-y divide-border">
            {(history.data ?? []).map((item) => (
              <li key={item.id} className="flex items-center justify-between gap-3 py-2">
                <span className="min-w-0 truncate">{item.name || item.style_label}</span>
                <Button size="sm" variant="ghost" icon={<Upload className="size-4 rotate-180" />} onClick={() => setResultId(item.id)}>Mở</Button>
              </li>
            ))}
          </ul>
        </section>
      </Page>
    </PageWorkspace>
  );
}

function CopyInput({ id, label, max, value, onChange }: { id: string; label: string; max: number; value: CopyField; onChange: (v: CopyField) => void }) {
  return (
    <div className="flex flex-col gap-2">
      <Field id={id} label={label}>
        {(props) => (
          <Input
            id={props.id}
            aria-describedby={props.describedBy}
            aria-invalid={props.invalid || undefined}
            maxLength={max}
            value={value.text}
            disabled={value.hidden}
            onChange={(e) => onChange({ ...value, text: e.target.value })}
            placeholder="Để AI đề xuất"
          />
        )}
      </Field>
      <label className="flex items-center gap-2 text-sm text-muted-foreground">
        <Checkbox checked={value.hidden} onCheckedChange={(c) => onChange({ ...value, hidden: c === true })} />
        Ẩn dòng này
      </label>
    </div>
  );
}
