"use client";

import { mutationErrorText } from "@/features/mutation-error";
import * as React from "react";
import { Copy, Sparkles, Upload } from "lucide-react";

import { PageWorkspace } from "@/components/layout/page";
import { CreateFrame, type MissingItem } from "@/components/layout/create-frame";
import {
  Button,
  Checkbox,
  Disclosure,
  ErrorState,
  Field,
  Input,
  InlineAlert,
  Panel,
  RadioCards,
  Skeleton,
  type RadioCardOption,
} from "@/components/ui";
import {
  FileDrop,
  JobProgress,
  Thumbnail,
  VideoPlayer,
  type MediaRef,
} from "@/components/ui/media";
import { useLocalDraft } from "@/hooks/use-local-draft";
import type { Job } from "@/types/job";
import { useCancelJob } from "@/lib/api/jobs";
import {
  copyValue,
  COPY_LIMITS,
  CHOICE_KEYS,
  firstAvailable,
  MOTIF_KEYS,
  MOVE_KEYS,
  PALETTE_KEYS,
  PHOTO_RULES,
  photoStillKept,
  framesDone,
  type CopyField,
} from "./logic";
import { messages } from "./messages";
import { useT } from "@/i18n";
import { useWhen } from "@/features/anime/parts";
import {
  resultIdOf,
  uploadPhoto,
  useAdJob,
  useProductHistory,
  useProductOptions,
  useProductResult,
  useStartAd,
  type ProductResult,
  type ProductStart,
} from "./api";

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
  return (
    !!v &&
    typeof v === "object" &&
    typeof (v as CopyField).text === "string" &&
    typeof (v as CopyField).hidden === "boolean"
  );
}

function isDraft(value: unknown): value is Draft {
  if (!value || typeof value !== "object") return false;
  const v = value as Draft;
  const photoOk =
    v.photo === null || (typeof v.photo?.id === "string" && typeof v.photo?.at === "number");
  return (
    typeof v.choice === "string" &&
    isCopy(v.name) &&
    isCopy(v.detail) &&
    isCopy(v.slogan) &&
    photoOk
  );
}

export function ProductPage() {
  const t = useT(messages);
  const when = useWhen();
  const options = useProductOptions();
  const history = useProductHistory();
  const draft = useLocalDraft<Draft>({
    key: DRAFT_KEY,
    version: DRAFT_VERSION,
    initial: EMPTY,
    validate: isDraft,
  });
  const [runId, setRunId] = React.useState<string | null>(null);
  const [resultId, setResultId] = React.useState<string | null>(null);
  const [reuseOf, setReuseOf] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [photoProgress, setPhotoProgress] = React.useState<number | null>(null);
  const start = useStartAd();
  const job = useAdJob(runId);
  const cancel = useCancelJob();
  const result = useProductResult(
    resultId ?? (job.data?.state === "done" ? resultIdOf(job.data) : null),
  );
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
      title: CHOICE_KEYS[c.key] ? t(CHOICE_KEYS[c.key].title) : c.label,
      description: CHOICE_KEYS[c.key] ? t(CHOICE_KEYS[c.key].note) : c.description,
      disabled: !c.available,
      disabledReason: c.available ? undefined : c.reason,
    }));
  }, [options.data, t]);

  const styleChoices: RadioCardOption[] = React.useMemo(
    () =>
      (options.data?.styles ?? []).map((s) => ({
        value: s.key,
        title: s.label,
        description: s.detail,
        disabled: false,
      })),
    [options.data],
  );

  const current = job.data;
  const running = current?.state === "queued" || current?.state === "running";
  // Never start on a disabled style: the first one that works is used until the person picks another.
  const choice = options.data
    ? firstAvailable(options.data.choices, draft.value.choice)
    : draft.value.choice;
  const director = choice === "director";
  const directorBlocked =
    director && options.data?.choices.find((c) => c.key === "director")?.available === false;
  const blocked = !options.data?.can_start ? options.data?.blocked_reason : null;
  const canStart =
    Boolean(photo && stillKept) && !running && !blocked && !directorBlocked && !start.isPending;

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
        onError: (e) => setError(mutationErrorText(e)),
      },
    );
  }

  // The finished run's film is shown unless the person opened another one from the history.
  const finishedId = current?.state === "done" ? resultIdOf(current) : null;
  const shownId = resultId ?? finishedId;

  const shown: ProductResult | undefined = result.data;
  const styleTitle = choices.find((c) => c.value === choice)?.title ?? "";
  const madeLines = [t("madeFrames"), t("madeStyle", { style: styleTitle }), t("madePhoto")];
  const missingItems: MissingItem[] = [];
  if (!photo)
    missingItems.push({
      id: "photo",
      text: t("needPhoto"),
      onSelect: () => document.getElementById("product-photo")?.scrollIntoView({ block: "center" }),
    });
  if (directorBlocked)
    missingItems.push({ id: "ollama", text: t("directorNeedsOllama"), href: "/settings/llm" });
  if (blocked) missingItems.push({ id: "setup", text: blocked, href: "/settings/studio" });
  const showResult = Boolean(current) || Boolean(shown);
  return (
    <PageWorkspace>
      <CreateFrame
        intro={t("intro")}
        alerts={
          <>
            {blocked ? (
              <InlineAlert tone="warning" title={t("blockedTitle")}>
                {blocked}
              </InlineAlert>
            ) : null}
            {photo && !stillKept ? (
              <InlineAlert tone="warning" title={t("expiredTitle")}>
                {t("expiredText")}
              </InlineAlert>
            ) : null}
            {error ? (
              <InlineAlert tone="danger" title={t("startFailed")}>
                {error}
              </InlineAlert>
            ) : null}
          </>
        }
        made={madeLines}
        missing={missingItems}
        action={
          <Button
            variant="primary"
            size="lg"
            icon={<Sparkles className="size-4" />}
            disabled={!canStart}
            onClick={() => run()}
          >
            {t("create")}
          </Button>
        }
        note={t("madeNote")}
      >
        {showResult ? (
          <section aria-labelledby="product-result" className="flex min-w-0 flex-col gap-4">
            <h2 id="product-result" className="text-base font-medium">
              {t("resultHeading")}
            </h2>
            {running && current ? (
              <Panel className="flex flex-col gap-3 p-4">
                <AdProgress job={current} request={start.variables} />
                <div>
                  <Button
                    size="sm"
                    variant="danger"
                    disabled={cancel.isPending}
                    onClick={() => cancel.mutate(current.id)}
                  >
                    {t("stop")}
                  </Button>
                </div>
              </Panel>
            ) : null}
            {current?.state === "failed" && current.problem ? (
              <InlineAlert tone="danger" title={current.problem.message}>
                {current.problem.hint}
              </InlineAlert>
            ) : null}
            {result.isPending && shownId ? <Skeleton className="aspect-[9/16] max-w-xs" /> : null}
            {shown ? (
              <Panel className="flex flex-col gap-4 p-4">
                {shown.video ? (
                  <VideoPlayer media={shown.video} label={shown.style_label} className="max-w-xs" />
                ) : null}
                <div className="flex flex-col gap-1 text-sm">
                  <span className="font-medium">{shown.style_label}</span>
                  <span className="text-muted-foreground">{shown.selection}</span>
                </div>
                {shown.direction ? (
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                    <dt className="text-muted-foreground">{t("paletteLabel")}</dt>
                    <dd>
                      {PALETTE_KEYS[shown.direction.palette]
                        ? t(PALETTE_KEYS[shown.direction.palette])
                        : shown.direction.palette}
                    </dd>
                    <dt className="text-muted-foreground">{t("motifLabel")}</dt>
                    <dd>
                      {MOTIF_KEYS[shown.direction.motif]
                        ? t(MOTIF_KEYS[shown.direction.motif])
                        : shown.direction.motif}
                    </dd>
                    {shown.direction.shots.map((s) => (
                      <React.Fragment key={s.shot}>
                        <dt className="text-muted-foreground">{t("shotLabel", { n: s.shot })}</dt>
                        <dd className="tabular-nums">
                          {MOVE_KEYS[s.move] ? t(MOVE_KEYS[s.move]) : s.move} ·{" "}
                          {t("shotFocus", { x: s.focus_x, y: s.focus_y })}
                        </dd>
                      </React.Fragment>
                    ))}
                  </dl>
                ) : null}
                <div className="flex flex-wrap gap-2">
                  {shown.video ? (
                    <a className="text-sm underline" href={shown.video.download}>
                      {t("download")}
                    </a>
                  ) : null}
                  <Button
                    size="sm"
                    variant="secondary"
                    icon={<Copy className="size-4" />}
                    disabled={!stillKept || running || start.isPending}
                    onClick={() => {
                      setReuseOf(shown.id);
                      run({ reuse_of: shown.id });
                    }}
                  >
                    {t("again")}
                  </Button>
                </div>
              </Panel>
            ) : null}
            {reuseOf ? <span className="sr-only">{t("againSr")}</span> : null}
          </section>
        ) : null}
        <section
          id="product-photo"
          aria-labelledby="product-input"
          className="flex min-w-0 flex-col gap-6"
        >
          <h2 id="product-input" className="text-base font-medium">
            {t("photoHeading")}
          </h2>
          <div className="flex flex-col gap-3">
            {photo && stillKept ? (
              <div className="flex items-center gap-3">
                <Thumbnail
                  src={photo.media.poster ?? photo.media.url}
                  kind="image"
                  alt={photo.name}
                  aspect={1}
                  className="size-20 rounded-md"
                />
                <div className="flex min-w-0 flex-col gap-1">
                  <span className="truncate text-sm">{photo.name}</span>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => draft.set((d) => ({ ...d, photo: null }))}
                  >
                    {t("changePhoto")}
                  </Button>
                </div>
              </div>
            ) : (
              <FileDrop
                label={t("photoLabel")}
                rules={PHOTO_RULES}
                hint={t("photoRules")}
                upload={async (file, opts) => {
                  setPhotoProgress(0);
                  const record = await uploadPhoto(file, {
                    ...opts,
                    onProgress: (p) => {
                      setPhotoProgress(p.fraction);
                      opts.onProgress(p);
                    },
                  });
                  setPhotoProgress(null);
                  draft.set((d) => ({
                    ...d,
                    photo: {
                      id: record.id,
                      media: record.media,
                      at: Date.now(),
                      name: record.original_name,
                    },
                  }));
                  return record.media;
                }}
              />
            )}
            {photoProgress !== null ? (
              <span className="text-muted-foreground text-xs">{t("uploading")}</span>
            ) : null}
          </div>

          <div className="flex flex-col gap-3">
            <h3 className="text-sm font-medium">{t("styleHeading")}</h3>
            {options.isPending ? <Skeleton className="h-24" /> : null}
            {options.isError ? (
              <ErrorState title={t("styleLoadError")} onRetry={() => options.refetch()} />
            ) : null}
            {options.data ? (
              <>
                <RadioCards
                  label={t("styleLabel")}
                  value={choice}
                  onValueChange={(v) => draft.set((d) => ({ ...d, choice: v }))}
                  options={choices}
                  columns={2}
                />
                <Disclosure title={t("styleFixed")}>
                  <RadioCards
                    label={t("styleFixedLabel")}
                    value={styleChoices.some((s) => s.value === choice) ? choice : ""}
                    onValueChange={(v) => draft.set((d) => ({ ...d, choice: v }))}
                    options={styleChoices}
                    columns={2}
                  />
                </Disclosure>
              </>
            ) : null}
          </div>

          <div className="flex flex-col gap-4">
            <h3 className="text-sm font-medium">{t("copyHeading")}</h3>
            <p className="text-muted-foreground text-sm">{t("copyHelp")}</p>
            <CopyInput
              id="product-name"
              label={t("copyName")}
              max={COPY_LIMITS.name}
              value={draft.value.name}
              onChange={(v) => draft.set((d) => ({ ...d, name: v }))}
            />
            <CopyInput
              id="product-detail"
              label={t("copyDetail")}
              max={COPY_LIMITS.detail}
              value={draft.value.detail}
              onChange={(v) => draft.set((d) => ({ ...d, detail: v }))}
            />
            <CopyInput
              id="product-slogan"
              label={t("copySlogan")}
              max={COPY_LIMITS.slogan}
              value={draft.value.slogan}
              onChange={(v) => draft.set((d) => ({ ...d, slogan: v }))}
            />
          </div>
        </section>

        <section
          aria-labelledby="product-history"
          className="border-border flex flex-col gap-3 border-t pt-6"
        >
          <h2 id="product-history" className="text-base font-medium">
            {t("historyHeading")}
          </h2>
          {history.isPending ? <Skeleton className="h-16" /> : null}
          {history.isError ? (
            <ErrorState title={t("historyLoadError")} onRetry={() => history.refetch()} />
          ) : null}
          {history.data?.length === 0 ? (
            <p className="text-muted-foreground text-sm">{t("historyEmpty")}</p>
          ) : null}
          <ul className="divide-border flex flex-col divide-y">
            {(history.data ?? []).map((item) => (
              <li key={item.id} className="flex items-center justify-between gap-3 py-2">
                <span className="min-w-0">
                  <span className="block truncate">{item.name || item.style_label}</span>
                  <span className="text-muted-foreground block text-xs tabular-nums">
                    {when(item.created_at)}
                  </span>
                </span>
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<Upload className="size-4 rotate-180" />}
                  onClick={() => setResultId(item.id)}
                >
                  {t("historyOpen")}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      </CreateFrame>
    </PageWorkspace>
  );
}

function CopyInput({
  id,
  label,
  max,
  value,
  onChange,
}: {
  id: string;
  label: string;
  max: number;
  value: CopyField;
  onChange: (v: CopyField) => void;
}) {
  const t = useT(messages);
  const placeholder = t("copyPlaceholder");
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
            placeholder={placeholder}
          />
        )}
      </Field>
      <label className="text-muted-foreground flex items-center gap-2 text-sm">
        <Checkbox
          checked={value.hidden}
          onCheckedChange={(c) => onChange({ ...value, hidden: c === true })}
        />
        {t("copyHide")}
      </label>
    </div>
  );
}

export function AdProgress({ job, request }: { job: Job; request?: Pick<ProductStart, "choice" | "reuse_of"> }) {
  const t = useT(messages);
  const stage = job.stage && job.stages.find((step) => step.state === "running")?.key;
  const recognizing =
    job.state === "running" &&
    stage === "plan" &&
    !request?.reuse_of &&
    (request?.choice === "auto" || request?.choice === "director");
  const frames = framesDone(job.progress, FRAME_TOTAL);
  return (
    <>
      <JobProgress job={recognizing ? { ...job, stage: "" } : job} />
      {recognizing && <p className="text-sm" role="status">{t("recognizing")}</p>}
      {job.state === "running" && (frames !== null || stage === "render") && (
        <p className="text-muted-foreground text-sm tabular-nums" aria-live="polite">
          {frames !== null ? t("frameProgress", { done: frames, total: FRAME_TOTAL }) : t("framePreparing")}
        </p>
      )}
    </>
  );
}
