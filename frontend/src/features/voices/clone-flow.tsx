"use client";
import * as React from "react";
import { Dialog, DialogContent, Button, Input, Textarea, Field, Checkbox, InlineAlert, Progress } from "@/components/ui";
import { AudioPlayer, WaveformRegion, fetchPeaks, type MediaRef, type Region } from "@/components/ui/media";
import { uploadFile } from "@/lib/upload";
import { api, unwrap } from "@/lib/api/client";
import { useCreateProfile } from "./api";

/** Steps of the profile flow. The screen after saving is not a step of the stepper. */
const STEPS = ["Tệp", "Chọn đoạn", "Lời thoại", "Quyền sử dụng", "Lưu"] as const;
const MIN_LEN = 3;
const MAX_LEN = 12;
const LOCAL_NOTE = "Tệp và đoạn mẫu chỉ ở trên máy này. Không gửi đi dịch vụ nào.";

type Upload = { id: string; media: MediaRef; original_name: string };
export type SavedProfile = { name: string; voiceIds: string[] };

export type CloneFlowProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Called once the profile is stored and its voices are known. */
  onSaved: (saved: SavedProfile) => void;
  /** After saving: play the profile's voice / compare it. */
  onPreview: (voiceIds: string[]) => void;
  onCompare: (voiceIds: string[]) => void;
};

/**
 * Ordered flow for a voice profile: file, segment on a waveform (3–12 s), listen to the cut,
 * exact transcript, rights (required), save, then try it and compare it.
 */
export function CloneFlow({ open, onOpenChange, onSaved, onPreview, onCompare }: CloneFlowProps) {
  const [step, setStep] = React.useState(0);
  const [done, setDone] = React.useState<SavedProfile | null>(null);
  const [upload, setUpload] = React.useState<Upload | null>(null);
  const [progress, setProgress] = React.useState<number | null>(null);
  const [region, setRegion] = React.useState<Region>({ start: 0, length: 8 });
  const [peaks, setPeaks] = React.useState<number[] | null>(null);
  const [name, setName] = React.useState("");
  const [transcript, setTranscript] = React.useState("");
  const [rights, setRights] = React.useState(false);
  const [cut, setCut] = React.useState<{ id: string; media: MediaRef; start: number; length: number } | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const create = useCreateProfile();

  const duration = upload?.media.duration ?? 0;
  const regionOk = region.length >= MIN_LEN && region.length <= MAX_LEN;
  // A cut counts only while the segment still matches it.
  const cutCurrent = cut !== null && cut.start === region.start && cut.length === region.length;

  React.useEffect(() => {
    if (!upload) return;
    const ac = new AbortController();
    fetchPeaks(upload.media, 240, ac.signal).then((p) => setPeaks(p)).catch(() => setPeaks(null));
    return () => ac.abort();
  }, [upload]);

  const reset = () => {
    setStep(0);
    setDone(null);
    setUpload(null);
    setProgress(null);
    setRegion({ start: 0, length: 8 });
    setName("");
    setTranscript("");
    setRights(false);
    setCut(null);
    setError(null);
  };

  const onFile = async (file: File) => {
    setError(null);
    setProgress(0);
    try {
      const data = await uploadFile<Upload>("/api/v1/studio/uploads/voice_reference", file, {
        onProgress: (p) => setProgress(Math.round((p.loaded / Math.max(1, p.total)) * 100)),
      });
      setUpload(data);
      setCut(null);
      setRegion({ start: 0, length: Math.min(8, data.media.duration ?? 8) });
    } catch {
      setError("Không tải được tệp. Kiểm tra định dạng (wav, mp3, m4a, flac, ogg, mp4, mov) và thử lại.");
    } finally {
      setProgress(null);
    }
  };

  const cutSegment = async () => {
    if (!upload || !regionOk) return;
    setBusy(true);
    setError(null);
    try {
      const out = await unwrap(api.POST("/api/v1/studio/voices/profiles/sample", { body: { upload_id: upload.id, start: region.start, duration: region.length } }));
      setCut({ id: out.sample_id, media: out.media, start: region.start, length: region.length });
    } catch {
      setError("Không cắt được đoạn này. Chọn đoạn từ 3 đến 12 giây nằm trong tệp.");
    } finally {
      setBusy(false);
    }
  };

  // Loops the chosen segment through the original file. Nothing is sent anywhere.
  const previewRegion = (r: Region) => {
    if (!upload) return () => undefined;
    const el = new Audio(upload.media.url);
    el.currentTime = r.start;
    const onTime = () => {
      if (el.currentTime >= r.start + r.length) el.currentTime = r.start;
    };
    el.addEventListener("timeupdate", onTime);
    void el.play().catch(() => undefined);
    return () => {
      el.removeEventListener("timeupdate", onTime);
      el.pause();
    };
  };

  const save = async () => {
    if (!upload || !cut || !cutCurrent) return;
    setError(null);
    setBusy(true);
    try {
      await create.mutateAsync({ name: name.trim(), transcript: transcript.trim(), rights: true, upload_id: upload.id, sample_id: cut.id, start: cut.start, duration: cut.length });
      // The save answers without a body: the new profile is found by its name in the list.
      const list = await unwrap(api.GET("/api/v1/studio/voices/profiles"));
      const made = [...list.items].reverse().find((p) => p.name === name.trim());
      const saved = { name: name.trim(), voiceIds: made?.engines.map((e) => e.voice_id) ?? [] };
      setDone(saved);
      onSaved(saved);
    } catch {
      setError("Không lưu được hồ sơ giọng. Kiểm tra lời thoại và quyền sử dụng rồi thử lại.");
    } finally {
      setBusy(false);
    }
  };

  const canNext = [
    Boolean(upload),
    Boolean(upload) && regionOk && cutCurrent,
    name.trim().length > 0 && transcript.trim().length > 0,
    rights,
    false,
  ][step];

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) reset();
        onOpenChange(o);
      }}
    >
      <DialogContent
        title={done ? "Đã lưu hồ sơ giọng" : "Tạo hồ sơ giọng"}
        description={done ? done.name : `Bước ${step + 1} / ${STEPS.length}: ${STEPS[step]}`}
        className="max-w-xl"
      >
        <div className="flex flex-col gap-4">
          {!done ? (
            <ol className="flex gap-1.5" aria-label="Các bước">
              {STEPS.map((s, i) => (
                <li key={s} aria-current={i === step ? "step" : undefined} className={`h-1 flex-1 rounded-full ${i <= step ? "bg-accent" : "bg-border"}`} title={s} />
              ))}
            </ol>
          ) : null}

          {done ? (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-muted-foreground">Hồ sơ “{done.name}” nằm trong mục Hồ sơ của tôi. Thử giọng này trên một câu, hoặc đặt cạnh giọng khác để so sánh.</p>
              <div className="flex flex-wrap gap-2">
                <Button variant="primary" disabled={done.voiceIds.length === 0} onClick={() => { onPreview(done.voiceIds); onOpenChange(false); }}>Nghe thử</Button>
                <Button variant="secondary" disabled={done.voiceIds.length === 0} onClick={() => { onCompare(done.voiceIds); onOpenChange(false); }}>So sánh</Button>
                <Button variant="ghost" onClick={() => onOpenChange(false)}>Đóng</Button>
              </div>
              {done.voiceIds.length === 0 ? <p className="text-xs text-muted-foreground">Chưa thấy giọng của hồ sơ trong danh sách. Tải lại trang rồi thử lại.</p> : null}
            </div>
          ) : null}

          {!done && step === 0 ? (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-muted-foreground">Chọn một đoạn ghi âm giọng cần sao chép. Tệp được giữ trên máy này.</p>
              <Field id="clone-file" label="Tệp ghi âm hoặc video">
                {(p) => <input id={p.id} type="file" accept=".wav,.mp3,.m4a,.flac,.ogg,.mp4,.mov" aria-describedby={p.describedBy} onChange={(e) => { const f = e.target.files?.[0]; if (f) void onFile(f); }} className="text-sm file:mr-3 file:rounded-md file:border file:border-border file:bg-surface file:px-3 file:py-1.5 file:text-sm file:text-foreground" />}
              </Field>
              {progress !== null ? <Progress label="Đang tải lên" value={progress} /> : null}
              {upload ? <p className="text-sm text-secondary-foreground">Đã nhận: {upload.original_name}</p> : null}
              <p className="text-xs text-muted-foreground">{LOCAL_NOTE}</p>
            </div>
          ) : null}

          {!done && step === 1 && upload ? (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-muted-foreground">Kéo hai mốc để chọn đoạn từ 3 đến 12 giây. Đoạn có một người nói, ít tiếng ồn sẽ cho kết quả tốt hơn.</p>
              {duration > 0 ? (
                <WaveformRegion
                  peaks={peaks}
                  duration={duration}
                  value={region}
                  onChange={(r) => setRegion(r)}
                  minLength={MIN_LEN}
                  maxLength={MAX_LEN}
                  onPreview={previewRegion}
                  label="Đoạn cần sao chép"
                />
              ) : (
                <InlineAlert tone="danger">Không đọc được độ dài tệp này. Thử tệp khác có âm thanh rõ hơn.</InlineAlert>
              )}
              <div className="flex flex-wrap items-center gap-2">
                <Button variant="primary" size="sm" loading={busy} onClick={() => void cutSegment()} disabled={!regionOk || duration <= 0 || cutCurrent}>
                  {cutCurrent ? "Đã cắt đoạn này" : "Cắt đoạn này"}
                </Button>
                {!regionOk ? <span className="text-xs text-danger">Đoạn phải dài từ 3 đến 12 giây.</span> : null}
              </div>
              {cut ? (
                <div className="flex flex-col gap-2">
                  <span className="text-sm font-medium text-foreground">Nghe đoạn đã cắt trước khi lưu</span>
                  <AudioPlayer media={cut.media} variant="row" group="clone-sample" />
                  {!cutCurrent ? <p className="text-xs text-muted-foreground">Đoạn đã đổi. Cắt lại để nghe đúng đoạn sẽ lưu.</p> : null}
                </div>
              ) : null}
            </div>
          ) : null}

          {!done && step === 2 ? (
            <div className="flex flex-col gap-3">
              <Field id="clone-name" label="Tên hồ sơ" hint="Tên để tìm lại trong danh sách.">
                {(p) => <Input id={p.id} aria-describedby={p.describedBy} value={name} maxLength={48} onChange={(e) => setName(e.target.value)} placeholder="Ví dụ: Giọng Minh" />}
              </Field>
              <Field id="clone-transcript" label="Lời thoại đúng với đoạn đã chọn" hint="Viết đúng từng chữ người nói trong đoạn này.">
                {(p) => <Textarea id={p.id} aria-describedby={p.describedBy} rows={3} maxLength={600} value={transcript} onChange={(e) => setTranscript(e.target.value)} />}
              </Field>
            </div>
          ) : null}

          {!done && step === 3 ? (
            <div className="flex flex-col gap-3">
              <label className="flex items-start gap-3 text-sm leading-6">
                <Checkbox className="mt-1" checked={rights} onCheckedChange={(c) => setRights(c === true)} />
                <span>Tôi có quyền dùng giọng này cho nội dung của mình, và người nói đã đồng ý.</span>
              </label>
              <p className="text-xs leading-5 text-muted-foreground">{LOCAL_NOTE}</p>
            </div>
          ) : null}

          {!done && step === 4 ? (
            <div className="flex flex-col gap-3">
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
                <dt className="text-muted-foreground">Tên</dt><dd className="text-foreground">{name.trim()}</dd>
                <dt className="text-muted-foreground">Đoạn</dt><dd className="font-mono tabular-nums text-foreground">{cut ? `${cut.start.toFixed(1)} s, dài ${cut.length.toFixed(1)} s` : "Chưa cắt"}</dd>
              </dl>
              <p className="text-xs text-muted-foreground">{LOCAL_NOTE}</p>
              <Button variant="primary" loading={busy} disabled={!cutCurrent} onClick={() => void save()}>Lưu hồ sơ giọng</Button>
            </div>
          ) : null}

          {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}

          {!done ? (
            <div className="flex justify-between gap-2 pt-1">
              <Button variant="ghost" onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={step === 0}>Quay lại</Button>
              {step < 4 ? <Button variant="primary" onClick={() => setStep((s) => s + 1)} disabled={!canNext}>Tiếp</Button> : null}
            </div>
          ) : null}
        </div>
      </DialogContent>
    </Dialog>
  );
}
