"use client";

import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select } from "@/components/ui/select";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Slider } from "@/components/ui/slider";
import { InlineAlert } from "@/components/ui/states";
import { VoicePicker } from "@/features/voices/voice-picker";
import { asApiError } from "@/lib/api/errors";
import type { UploadProgress } from "@/lib/upload";
import { CatalogueField } from "./fields";
import { uploadAsset, useGenerateScript, useScriptRun, type GenerateRun } from "./api";
import { ASPECT_LABEL, sourcesByGroup, type CatalogueOut, type Params, type SourceOut } from "./state";
import { NarrationPreview } from "./narration";
import { useScriptOptions } from "@/features/scripts/api";

export type StepCommon = {
  form: Params;
  set: (patch: Partial<Params>) => void;
  catalogue: CatalogueOut | undefined;
  /** Field id prefix, so a missing entry can jump to its field. */
  idPrefix: string;
  /** Consents the last check gave for the inputs on screen (empty until the check answers). */
  consents?: Array<{ flag: string; label: string; cost: string; signature: string }>;
};

const LANGUAGES = ["vi", "en", "zh", "ja", "ko", "th", "fr", "de", "es"];
/** The select needs a real value for "auto"; the request takes an empty language for it. */
const AUTO = "auto";

function languageName(code: string): string {
  if (!code) return "Tự động nhận diện";
  try {
    return new Intl.DisplayNames(["vi"], { type: "language" }).of(code) ?? code;
  } catch {
    return code;
  }
}

/** Two to four choices people usually need; everything else goes under "Tùy chỉnh thêm". */
function Advanced({ children, title = "Tùy chỉnh thêm" }: { children: React.ReactNode; title?: string }) {
  return (
    <details className="group rounded-lg border border-border/70 px-4 py-3">
      <summary className="cursor-pointer select-none text-sm font-medium text-secondary-foreground marker:text-muted-foreground">{title}</summary>
      <div className="mt-4 flex flex-col gap-5">{children}</div>
    </details>
  );
}

function fieldOf(catalogue: CatalogueOut | undefined, param: string) {
  for (const group of catalogue?.groups ?? []) {
    const hit = group.fields.find((f) => f.param === param);
    if (hit) return hit;
  }
  return undefined;
}

function FieldFrom({ common, param, fonts }: { common: StepCommon; param: string; fonts?: Array<{ value: string; label: string }> }) {
  const field = fieldOf(common.catalogue, param);
  if (!field) return null;
  return (
    <div id={`${common.idPrefix}-${param}`}>
      <CatalogueField
        field={field}
        value={common.form[param]}
        onChange={(value) => common.set({ [param]: value })}
        fonts={fonts}
        idPrefix={common.idPrefix}
      />
    </div>
  );
}

// ---------- Kịch bản ----------

export function StepScript({ common }: { common: StepCommon }) {
  const { form, set } = common;
  const generate = useGenerateScript();
  const [jobId, setJobId] = useState<string | null>(null);
  const run = useScriptRun(jobId);
  const [problem, setProblem] = useState<string | null>(null);
  // One undo for the last action that overwrote fields (clear, write by AI, restore). Undo puts the old values back.
  const [undo, setUndo] = useState<{ label: string; patch: Partial<Params> } | null>(null);
  const scriptOptions = useScriptOptions();
  const applied = useRef<string | null>(null);

  const finished = run.data && run.data.job_id === jobId ? run.data : null;
  useEffect(() => {
    if (!finished || applied.current === finished.job_id) return;
    // Writing the answer of a finished job into the form is the one place this must happen (external job state).
    if (finished.state === "done" && finished.result) {
      applied.current = finished.job_id;
      // The undo is recorded when the answer is written: the job's own result is the external state this effect syncs.
      // eslint-disable-next-line react-hooks/set-state-in-effect -- records the undo for the overwrite made just above
      setUndo({ label: "Hoàn tác viết lại", patch: { video_script: String(form.video_script ?? ""), video_terms: String(form.video_terms ?? "") } });
      set({ video_script: finished.result.script, video_terms: finished.result.keywords.join(", ") });
    } else if (["failed", "cancelled", "interrupted"].includes(finished.state)) {
      applied.current = finished.job_id;
      setProblem(finished.problem?.message || "Chưa viết được kịch bản. Thử lại sau ít phút.");
    }
    // The run is the input; set is recreated each render but only writes once per job.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [finished?.job_id, finished?.state]);
  const writing = generate.isPending || (finished !== null && ["queued", "running"].includes(finished.state));

  const start = () => {
    setProblem(null);
    const subject = String(form.video_subject ?? "").trim();
    if (!subject) {
      setProblem("Nhập chủ đề trước khi viết kịch bản.");
      return;
    }
    generate.mutate(
      {
        subject,
        language: String(form.video_language ?? ""),
        paragraphs: Number(form.paragraph_number ?? 1),
        style_prompt: String(form.video_script_prompt ?? ""),
        system_prompt: String(form.custom_system_prompt ?? ""),
        match_keywords_to_script: Boolean(form.match_materials_to_script),
        idempotency_key: `sources-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`,
      },
      {
        onSuccess: (r: GenerateRun) => setJobId(r.job_id),
        onError: (e: unknown) => setProblem(asApiError(e).message),
      },
    );
  };

  const clear = (field: "video_script" | "video_terms") => {
    setUndo({ label: "Hoàn tác xóa", patch: { [field]: String(form[field] ?? "") } });
    set({ [field]: "" });
  };

  /** Puts the real default system prompt of the server in the field (not an empty box). */
  const restoreSystemPrompt = () => {
    const current = String(form.custom_system_prompt ?? "");
    setUndo({ label: "Hoàn tác khôi phục", patch: { custom_system_prompt: current } });
    set({ custom_system_prompt: scriptOptions.data?.default_system_prompt ?? "" });
  };

  return (
    <div className="flex flex-col gap-6">
      <Field id={`${common.idPrefix}-video_subject`} label="Chủ đề video" hint="Một câu nói video nói về điều gì.">
        {({ id, describedBy, invalid }) => (
          <Input
            id={id}
            aria-describedby={describedBy}
            invalid={invalid}
            maxLength={500}
            placeholder="Ví dụ: Vì sao cà phê buổi sáng làm tỉnh táo"
            value={String(form.video_subject ?? "")}
            onChange={(e) => set({ video_subject: e.target.value })}
          />
        )}
      </Field>

      <Field id={`${common.idPrefix}-video_language`} label="Ngôn ngữ lời đọc">
        {({ id, describedBy }) => (
          <Select
            id={id}
            aria-describedby={describedBy}
            value={String(form.video_language ?? "") || AUTO}
            options={[AUTO, ...LANGUAGES].map((code) => ({ value: code, label: languageName(code === AUTO ? "" : code) }))}
            onValueChange={(v) => set({ video_language: v === AUTO ? "" : v })}
          />
        )}
      </Field>

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-medium text-secondary-foreground">Kịch bản</span>
          <div className="flex flex-wrap gap-2">
            {undo ? (
              <Button variant="ghost" size="sm" onClick={() => { set(undo.patch); setUndo(null); }}>
                {undo.label}
              </Button>
            ) : null}
            <Button variant="secondary" size="sm" loading={writing} disabled={writing} onClick={start}>
              {writing ? "Đang viết…" : "Viết kịch bản bằng AI"}
            </Button>
          </div>
        </div>
        <Textarea
          id={`${common.idPrefix}-video_script`}
          rows={8}
          maxLength={20000}
          placeholder="Viết lời đọc, hoặc để AI viết từ chủ đề."
          value={String(form.video_script ?? "")}
          onChange={(e) => set({ video_script: e.target.value })}
        />
        <div className="flex justify-end">
          <button type="button" className="text-xs text-muted-foreground underline underline-offset-4" onClick={() => clear("video_script")}>
            Xóa kịch bản
          </button>
        </div>
        {problem ? <InlineAlert tone="danger" title="Chưa viết được kịch bản">{problem}</InlineAlert> : null}
      </div>

      <Field id={`${common.idPrefix}-video_terms`} label="Từ khóa tìm hình" hint="Cách nhau bằng dấu phẩy. Dùng để tìm video và ảnh.">
        {({ id, describedBy }) => (
          <Input
            id={id}
            aria-describedby={describedBy}
            value={String(form.video_terms ?? "")}
            onChange={(e) => set({ video_terms: e.target.value })}
          />
        )}
      </Field>

      <Advanced>
        <div id={`${common.idPrefix}-paragraph_number`}>
          <Slider
            id={`${common.idPrefix}-paragraph-slider`}
            label="Số đoạn của kịch bản"
            value={Number(form.paragraph_number ?? 1)}
            min={1}
            max={10}
            step={1}
            onValueChange={(v) => set({ paragraph_number: v })}
          />
        </div>
        <Field id={`${common.idPrefix}-video_script_prompt`} label="Yêu cầu thêm cho kịch bản" hint="Giọng văn, đối tượng, điều cần tránh. Tối đa 2000 ký tự.">
          {({ id, describedBy }) => (
            <Textarea id={id} aria-describedby={describedBy} rows={3} maxLength={2000} value={String(form.video_script_prompt ?? "")} onChange={(e) => set({ video_script_prompt: e.target.value })} />
          )}
        </Field>
        <Field id={`${common.idPrefix}-custom_system_prompt`} label="Lời nhắc hệ thống" hint="Để trống để dùng lời nhắc mặc định của ứng dụng. Tối đa 8000 ký tự.">
          {({ id, describedBy }) => (
            <Textarea id={id} aria-describedby={describedBy} rows={5} maxLength={8000} value={String(form.custom_system_prompt ?? "")} onChange={(e) => { setUndo(null); set({ custom_system_prompt: e.target.value }); }} />
          )}
        </Field>
        <div>
          <Button variant="ghost" size="sm" disabled={!scriptOptions.data?.default_system_prompt} onClick={restoreSystemPrompt}>
            Khôi phục lời nhắc mặc định
          </Button>
        </div>
        <FieldFrom common={common} param="match_materials_to_script" />
      </Advanced>
    </div>
  );
}

// ---------- Hình ảnh ----------

export function StepImage({ common, sources }: { common: StepCommon; sources: SourceOut[] }) {
  const { form, set } = common;
  const current = sources.find((s) => s.id === form.video_source);
  const groups = sourcesByGroup(sources);
  const [uploading, setUploading] = useState<Array<{ name: string; progress: number }>>([]);
  const [uploadProblem, setUploadProblem] = useState<string | null>(null);
  const materials = (Array.isArray(form.video_materials) ? form.video_materials : []) as string[];
  const notReady = sources.filter((s) => !s.ready && s.group !== "local");
  const isLocal = current?.group === "local";

  const pick = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploadProblem(null);
    const added: string[] = [];
    for (const file of Array.from(files)) {
      const controller = new AbortController();
      setUploading((list) => [...list, { name: file.name, progress: 0 }]);
      try {
        const result = await uploadAsset("material", file, controller.signal, (p: UploadProgress) =>
          setUploading((list) => list.map((u) => (u.name === file.name ? { ...u, progress: p.fraction } : u))),
        );
        added.push(result.id);
      } catch (error) {
        setUploadProblem(asApiError(error).message);
      } finally {
        setUploading((list) => list.filter((u) => u.name !== file.name));
      }
    }
    if (added.length) set({ video_materials: [...materials, ...added] });
  };

  return (
    <div className="flex flex-col gap-6">
      <Field id={`${common.idPrefix}-video_source`} label="Nguồn hình">
        {({ id, describedBy }) => (
          <Select
            id={id}
            aria-describedby={describedBy}
            value={String(form.video_source ?? "pexels")}
            groups={groups.map((g) => ({
              label: g.label,
              options: g.items.map((s) => ({ value: s.id, label: s.ready ? s.label : `${s.label} (chưa thiết lập)` })),
            }))}
            onValueChange={(v) => set({ video_source: v })}
          />
        )}
      </Field>

      {current && !current.ready && current.missing ? (
        <InlineAlert tone="warning" title={`${current.label} chưa sẵn sàng`}>
          {current.missing}{" "}
          {current.settings_link ? <a className="text-accent underline underline-offset-4" href={current.settings_link}>Mở cài đặt</a> : null}
        </InlineAlert>
      ) : null}

      {isLocal ? (
        <div className="flex flex-col gap-3">
          <label className="flex flex-col gap-2 text-sm">
            <span className="font-medium text-secondary-foreground">Tải video hoặc ảnh của bạn</span>
            <input
              type="file"
              multiple
              accept="video/*,image/*"
              className="text-sm file:mr-3 file:rounded-md file:border file:border-border file:bg-elevated file:px-3 file:py-1.5"
              onChange={(e) => void pick(e.target.files)}
            />
          </label>
          {uploading.map((u) => (
            <div key={u.name} className="flex items-center gap-3 text-sm">
              <span className="min-w-0 flex-1 truncate">{u.name}</span>
              <progress className="h-1.5 w-32" value={u.progress} max={1} aria-label={`Đang tải ${u.name}`} />
            </div>
          ))}
          {materials.length > 0 ? (
            <p className="text-sm text-muted-foreground">Đã chọn {materials.length} tệp.</p>
          ) : null}
          {materials.length > 0 ? (
            <div>
              <Button variant="ghost" size="sm" onClick={() => set({ video_materials: null })}>Bỏ các tệp đã chọn</Button>
            </div>
          ) : null}
          {uploadProblem ? <InlineAlert tone="danger" title="Không tải được tệp">{uploadProblem}</InlineAlert> : null}
        </div>
      ) : null}

      <div className="grid gap-5 sm:grid-cols-2">
        <FieldFrom common={common} param="video_aspect" />
        <FieldFrom common={common} param="video_concat_mode" />
      </div>
      {(current?.fields ?? []).map((f) => (
        <CatalogueField key={f.param} field={f} value={form[f.param]} onChange={(v) => set({ [f.param]: v })} idPrefix={common.idPrefix} />
      ))}

      <Advanced>
        <div className="grid gap-5 sm:grid-cols-2">
          <FieldFrom common={common} param="video_transition_mode" />
          <FieldFrom common={common} param="video_clip_duration" />
          <FieldFrom common={common} param="video_clip_speed" />
          <FieldFrom common={common} param="video_count" />
          <FieldFrom common={common} param="n_threads" />
        </div>
        <p className="text-xs text-muted-foreground">
          Khung hình hiện có: {Object.values(ASPECT_LABEL).join(" · ")}
        </p>
        {notReady.length > 0 ? (
          <p className="text-xs text-muted-foreground">
            Các nguồn chưa thiết lập vẫn xuất hiện để bạn biết: {notReady.map((s) => s.label).join(", ")}.
          </p>
        ) : null}
      </Advanced>
    </div>
  );
}

// ---------- Giọng đọc ----------

/** Voice settings for a voice; a provider-qualified name ("provider:voice") opens its own section. */
function voiceSettingsHref(voice: string): string {
  const provider = voice.includes(":") ? voice.split(":")[0] : "";
  return provider ? `/settings/voice?provider=${encodeURIComponent(provider)}` : "/settings/voice";
}

export function StepVoice({ common }: { common: StepCommon }) {
  const { form, set } = common;
  const [uploadName, setUploadName] = useState<string | null>(null);
  const [uploadProblem, setUploadProblem] = useState<string | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const hasOwn = Boolean(form.custom_audio_file);

  const pick = async (file: File | undefined) => {
    if (!file) return;
    setUploadProblem(null);
    setUploadName(file.name);
    setProgress(0);
    const controller = new AbortController();
    try {
      const result = await uploadAsset("voiceover", file, controller.signal, (p) => setProgress(p.fraction));
      set({ custom_audio_file: result.id });
    } catch (error) {
      setUploadProblem(asApiError(error).message);
    } finally {
      setProgress(null);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <Field id={`${common.idPrefix}-voice_name`} label="Giọng đọc" hint={hasOwn ? "Đang dùng giọng đọc tự tải lên, giọng này không cần chọn." : undefined}>
        {() => (
          <VoicePicker
            id={`${common.idPrefix}-voice`}
            label="Giọng đọc"
            value={String(form.voice_name ?? "") || null}
            disabled={hasOwn}
            onChange={(voiceId) => set({ voice_name: voiceId })}
            placeholder="Chọn giọng đọc"
          />
        )}
      </Field>

      <div className="grid gap-5 sm:grid-cols-2">
        <FieldFrom common={common} param="voice_volume" />
      </div>

      {hasOwn ? null : (
        <NarrationPreview
          idPrefix={`${common.idPrefix}-voice`}
          inputs={{
            text: String(form.video_script || form.video_subject || ""),
            voice: String(form.voice_name ?? ""),
            rate: Number(form.voice_rate ?? 1),
            volume: Number(form.voice_volume ?? 1),
          }}
          paidConsent={common.consents?.find((c) => c.flag === "useapi_voice") ?? null}
          consentTicked={form.useapi_voice === true}
          onConsentChange={(on) => set({ useapi_voice: on })}
          settingsHref={voiceSettingsHref(String(form.voice_name ?? ""))}
        />
      )}

      <Advanced title="Giọng đọc tự tải lên và tốc độ">
        <label className="flex flex-col gap-2 text-sm">
          <span className="font-medium text-secondary-foreground">Tệp lời đọc của bạn (mp3, wav, m4a, aac, flac, ogg)</span>
          <input type="file" accept=".mp3,.wav,.m4a,.aac,.flac,.ogg,audio/*" className="text-sm file:mr-3 file:rounded-md file:border file:border-border file:bg-elevated file:px-3 file:py-1.5" onChange={(e) => void pick(e.target.files?.[0])} />
        </label>
        {progress !== null ? (
          <div className="flex items-center gap-3 text-sm">
            <span className="min-w-0 flex-1 truncate">{uploadName}</span>
            <progress className="h-1.5 w-32" value={progress} max={1} aria-label={`Đang tải ${uploadName ?? ""}`} />
          </div>
        ) : null}
        {hasOwn ? (
          <div>
            <Button variant="ghost" size="sm" onClick={() => set({ custom_audio_file: null })}>Bỏ tệp lời đọc</Button>
          </div>
        ) : null}
        {uploadProblem ? <InlineAlert tone="danger" title="Không tải được tệp">{uploadProblem}</InlineAlert> : null}
        <FieldFrom common={common} param="voice_rate" />
      </Advanced>
    </div>
  );
}

// ---------- Nhạc ----------

export function StepMusic({ common }: { common: StepCommon }) {
  const { form, set } = common;
  const bgmType = String(form.bgm_type ?? "random");
  const [progress, setProgress] = useState<number | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const pick = async (file: File | undefined) => {
    if (!file) return;
    setProblem(null);
    setProgress(0);
    try {
      const result = await uploadAsset("bgm", file, new AbortController().signal, (p) => setProgress(p.fraction));
      set({ bgm_file: result.id, bgm_type: "custom" });
    } catch (error) {
      setProblem(asApiError(error).message);
    } finally {
      setProgress(null);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <SegmentedControl
        label="Nhạc nền"
        value={bgmType === "" ? "none" : bgmType}
        onValueChange={(v) => set({ bgm_type: v === "none" ? "" : v })}
        fullWidth
        options={[
          { value: "random", label: "Ngẫu nhiên" },
          { value: "custom", label: "Tệp của bạn" },
          { value: "none", label: "Không có" },
        ]}
      />
      {bgmType === "custom" ? (
        <div className="flex flex-col gap-3">
          <label className="flex flex-col gap-2 text-sm">
            <span className="font-medium text-secondary-foreground">Tải nhạc nền (mp3, wav, m4a, aac, flac, ogg)</span>
            <input type="file" accept=".mp3,.wav,.m4a,.aac,.flac,.ogg,audio/*" className="text-sm file:mr-3 file:rounded-md file:border file:border-border file:bg-elevated file:px-3 file:py-1.5" onChange={(e) => void pick(e.target.files?.[0])} />
          </label>
          {progress !== null ? <progress className="h-1.5 w-full" value={progress} max={1} aria-label="Đang tải nhạc nền" /> : null}
          {form.bgm_file ? <p className="text-sm text-muted-foreground">Đã có tệp nhạc nền.</p> : null}
          {problem ? <InlineAlert tone="danger" title="Không tải được nhạc">{problem}</InlineAlert> : null}
        </div>
      ) : null}
      {bgmType !== "" ? <FieldFrom common={common} param="bgm_volume" /> : null}
    </div>
  );
}

// ---------- Phụ đề ----------

export function StepSubtitle({ common }: { common: StepCommon }) {
  const { form, set } = common;
  const fonts = (common.catalogue?.fonts ?? []).map((f) => ({ value: f.value, label: f.label }));
  const on = form.subtitle_enabled !== false;
  const size = Number(form.font_size ?? 60);
  const color = String(form.text_fore_color ?? "#FFFFFF");
  const stroke = String(form.stroke_color ?? "#000000");
  const strokeWidth = Number(form.stroke_width ?? 1.5);
  const position = String(form.subtitle_position ?? "bottom");
  const aspect = String(form.video_aspect ?? "9:16");

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between gap-4">
        <span className="text-sm font-medium text-secondary-foreground">Có phụ đề</span>
        <FieldFrom common={common} param="subtitle_enabled" />
      </div>
      {on ? (
        <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_minmax(200px,260px)]">
          <div className="flex flex-col gap-5">
            <Field id={`${common.idPrefix}-subtitle_position`} label="Vị trí">
              {() => (
                <SegmentedControl
                  label="Vị trí phụ đề"
                  value={position}
                  onValueChange={(v) => set({ subtitle_position: v })}
                  fullWidth
                  options={[
                    { value: "top", label: "Trên" },
                    { value: "center", label: "Giữa" },
                    { value: "bottom", label: "Dưới" },
                  ]}
                />
              )}
            </Field>
            <div className="grid gap-5 sm:grid-cols-2">
              <FieldFrom common={common} param="font_name" fonts={fonts} />
              <FieldFrom common={common} param="font_size" />
              <FieldFrom common={common} param="text_fore_color" />
              <FieldFrom common={common} param="stroke_color" />
            </div>
            <Advanced>
              <FieldFrom common={common} param="stroke_width" />
              <FieldFrom common={common} param="subtitle_display_mode" />
              <FieldFrom common={common} param="subtitle_animation" />
              <FieldFrom common={common} param="text_background_color" />
              <FieldFrom common={common} param="rounded_subtitle_background" />
              {position === "custom" ? <FieldFrom common={common} param="custom_position" /> : null}
            </Advanced>
          </div>
          <SubtitlePreview
            aspect={aspect}
            position={position}
            fontName={String(form.font_name ?? "")}
            fontUrl={(common.catalogue?.fonts ?? []).find((f) => f.value === form.font_name)?.url ?? ""}
            size={size}
            color={color}
            stroke={stroke}
            strokeWidth={strokeWidth}
            background={typeof form.text_background_color === "string" ? form.text_background_color : ""}
            rounded={form.rounded_subtitle_background === true}
          />
        </div>
      ) : null}
    </div>
  );
}

/** Only a font file the API serves (a relative media path) is loaded; anything else is refused. */
const FONT_URL = /^\/api\/v1\/studio\/media\/fonts\/[A-Za-z0-9_.-]+$/;
/** Frame height the video is rendered at, per ratio: the preview scales the text to it. */
function referenceHeight(aspect: string): number {
  return aspect === "9:16" ? 1920 : 1080;
}

/**
 * The subtitle drawn over a neutral frame in the chosen ratio. The font is the real font file of the video (served by the API),
 * and the size, outline and box scale to the frame the way the video scales them to its own height.
 */
function SubtitlePreview({
  aspect, position, fontName, fontUrl, size, color, stroke, strokeWidth, background, rounded,
}: {
  aspect: string; position: string; fontName: string; fontUrl: string; size: number; color: string; stroke: string;
  strokeWidth: number; background: string; rounded: boolean;
}) {
  const frame = aspect === "16:9" ? "aspect-video w-full" : aspect === "1:1" ? "aspect-square w-[62%]" : "aspect-[9/16] w-[46%]";
  const vertical = position === "top" ? "items-start pt-[6%]" : position === "center" ? "items-center" : "items-end pb-[6%]";
  const family = "MPT subtitle preview";
  const safeUrl = FONT_URL.test(fontUrl) ? fontUrl : "";
  const ref = referenceHeight(aspect);
  const pct = (px: number) => `${(px / ref) * 100}cqh`;
  return (
    <div className="flex flex-col gap-2">
      <span className="text-sm font-medium text-secondary-foreground">Xem trước</span>
      {safeUrl ? (
        <style>{`@font-face{font-family:"${family}";src:url("${safeUrl}") format("truetype");font-display:block}`}</style>
      ) : null}
      <div
        className={`${frame} relative mx-auto flex justify-center overflow-hidden rounded-lg bg-elevated ${vertical}`}
        style={{ containerType: "size" }}
        aria-label="Xem trước phụ đề"
        data-font={fontName}
      >
        <span
          className="max-w-[90%] text-center leading-tight"
          style={{
            fontFamily: safeUrl ? `"${family}", sans-serif` : "sans-serif",
            fontWeight: 600,
            color,
            fontSize: pct(size),
            WebkitTextStroke: `${pct(Math.max(0, strokeWidth))} ${stroke}`,
            paintOrder: "stroke fill",
            backgroundColor: background || undefined,
            borderRadius: background && rounded ? "0.6em" : undefined,
            padding: background ? "0.15em 0.5em" : undefined,
          }}
        >
          Đây là phụ đề mẫu
        </span>
      </div>
      <p className="text-xs text-muted-foreground">Phông chữ và cỡ chữ theo đúng tệp của video, vẽ trên khung {aspect}.</p>
    </div>
  );
}

// ---------- Xuất video ----------

export function StepExport({ common }: { common: StepCommon }) {
  const { form } = common;
  return (
    <div className="flex flex-col gap-6">
      <Advanced title="Đăng tự động">
        <FieldFrom common={common} param="upload_post_auto_upload" />
        {form.upload_post_auto_upload ? (
          <>
            <FieldFrom common={common} param="upload_post_platforms" />
          </>
        ) : null}
      </Advanced>
    </div>
  );
}
