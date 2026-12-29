"use client";
import * as React from "react";
import { Dialog, DialogContent, Button, Input, Textarea, Field, Checkbox, InlineAlert, Progress } from "@/components/ui";
import { AudioPlayer, type MediaRef } from "@/components/ui/media";
import { uploadFile } from "@/lib/upload";
import { api, unwrap } from "@/lib/api/client";
import { useCreateProfile } from "./api";

const STEPS = ["Tệp", "Chọn đoạn", "Lời thoại", "Quyền sử dụng", "Nghe thử và lưu"] as const;
type Upload = { id: string; media: MediaRef; original_name: string };

/** Ordered flow for a voice profile. Nothing is saved before the rights step is confirmed. */
export function CloneFlow({ open, onOpenChange, onSaved }: { open: boolean; onOpenChange: (o: boolean) => void; onSaved: (key: string) => void }) {
  const [step, setStep] = React.useState(0);
  const [upload, setUpload] = React.useState<Upload | null>(null);
  const [progress, setProgress] = React.useState<number | null>(null);
  const [start, setStart] = React.useState(0);
  const [duration, setDuration] = React.useState(8);
  const [name, setName] = React.useState("");
  const [transcript, setTranscript] = React.useState("");
  const [rights, setRights] = React.useState(false);
  const [sampleMedia, setSampleMedia] = React.useState<MediaRef | null>(null);
  const [sampleId, setSampleId] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const create = useCreateProfile();

  const durationOk = duration >= 3 && duration <= 12;
  const canNext = [
    Boolean(upload),
    Boolean(upload) && durationOk && start >= 0,
    transcript.trim().length > 0 && name.trim().length > 0,
    rights,
    false,
  ][step];

  const onFile = async (file: File) => {
    setError(null);
    setProgress(0);
    try {
      const data = await uploadFile<Upload>("/api/v1/studio/uploads/voice_reference", file, {
        onProgress: (p) => setProgress(Math.round((p.loaded / Math.max(1, p.total)) * 100)),
      });
      setUpload(data);
      setProgress(null);
    } catch {
      setProgress(null);
      setError("Không tải được tệp. Kiểm tra định dạng (wav, mp3, m4a, flac, ogg, mp4, mov) và thử lại.");
    }
  };

  const cutSample = async () => {
    if (!upload) return;
    setBusy(true);
    setError(null);
    try {
      const out = await unwrap(api.POST("/api/v1/studio/voices/profiles/sample", { body: { upload_id: upload.id, start, duration } }));
      setSampleId(out.sample_id);
      setSampleMedia(out.media);
    } catch {
      setError("Không cắt được đoạn mẫu. Chọn đoạn từ 3 đến 12 giây nằm trong tệp.");
    } finally {
      setBusy(false);
    }
  };

  const save = () => {
    if (!upload || !sampleId) return;
    setError(null);
    create.mutate(
      { name: name.trim(), transcript: transcript.trim(), rights: true, upload_id: upload.id, sample_id: sampleId, start, duration },
      {
        onSuccess: (p) => {
          onSaved(p.key);
          onOpenChange(false);
        },
        onError: () => setError("Không lưu được hồ sơ giọng. Kiểm tra lời thoại và quyền sử dụng rồi thử lại."),
      },
    );
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title="Tạo hồ sơ giọng" description={`Bước ${step + 1} / ${STEPS.length}: ${STEPS[step]}`} className="max-w-xl">
        <div className="flex flex-col gap-4">
          <ol className="flex gap-1.5" aria-label="Các bước">
            {STEPS.map((s, i) => (
              <li key={s} aria-current={i === step ? "step" : undefined} className={`h-1 flex-1 rounded-full ${i <= step ? "bg-accent" : "bg-border"}`} title={s} />
            ))}
          </ol>

          {step === 0 ? (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-muted-foreground">Chọn một đoạn ghi âm giọng cần sao chép. Tệp được giữ trên máy này.</p>
              <Field id="clone-file" label="Tệp ghi âm hoặc video">
                {(p) => <input id={p.id} type="file" accept=".wav,.mp3,.m4a,.flac,.ogg,.mp4,.mov" aria-describedby={p.describedBy} onChange={(e) => { const f = e.target.files?.[0]; if (f) void onFile(f); }} className="text-sm file:mr-3 file:rounded-md file:border file:border-border file:bg-surface file:px-3 file:py-1.5 file:text-sm file:text-foreground" />}
              </Field>
              {progress !== null ? <Progress label="Đang tải lên" value={progress} /> : null}
              {upload ? <p className="text-sm text-secondary-foreground">Đã nhận: {upload.original_name}</p> : null}
            </div>
          ) : null}

          {step === 1 ? (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-muted-foreground">Chọn đoạn từ 3 đến 12 giây. Đoạn có một người nói, ít tiếng ồn sẽ cho kết quả tốt hơn.</p>
              {upload ? <AudioPlayer media={upload.media} variant="full" group="clone" /> : null}
              <div className="grid grid-cols-2 gap-3">
                <Field id="clone-start" label="Bắt đầu (giây)"><Input id="clone-start" type="number" mono min={0} step={0.5} value={start} onChange={(e) => setStart(Number(e.target.value) || 0)} /></Field>
                <Field id="clone-duration" label="Độ dài (giây)" error={durationOk ? undefined : "Từ 3 đến 12 giây"}>{(p) => <Input id={p.id} aria-describedby={p.describedBy} invalid={!durationOk} type="number" mono min={3} max={12} step={0.5} value={duration} onChange={(e) => setDuration(Number(e.target.value))} />}</Field>
              </div>
              <Button variant="secondary" size="sm" loading={busy} onClick={() => void cutSample()} disabled={!durationOk}>Cắt đoạn này để nghe thử</Button>
              {sampleMedia ? <AudioPlayer media={sampleMedia} variant="row" group="clone-sample" /> : null}
            </div>
          ) : null}

          {step === 2 ? (
            <div className="flex flex-col gap-3">
              <Field id="clone-name" label="Tên hồ sơ"><Input id="clone-name" value={name} maxLength={48} onChange={(e) => setName(e.target.value)} placeholder="Ví dụ: Giọng Minh" /></Field>
              <Field id="clone-transcript" label="Lời thoại đúng với đoạn đã chọn" hint="Viết đúng từng chữ người nói trong đoạn này.">
                {(p) => <Textarea id={p.id} aria-describedby={p.describedBy} rows={3} maxLength={600} value={transcript} onChange={(e) => setTranscript(e.target.value)} />}
              </Field>
            </div>
          ) : null}

          {step === 3 ? (
            <div className="flex flex-col gap-3">
              <label className="flex items-start gap-3 text-sm leading-6">
                <Checkbox className="mt-1" checked={rights} onCheckedChange={(c) => setRights(c === true)} />
                <span>Tôi có quyền dùng giọng này cho nội dung của mình, và người nói đã đồng ý.</span>
              </label>
              <p className="text-xs leading-5 text-muted-foreground">Tệp mẫu và hồ sơ ở lại trên máy này. Không gửi đi dịch vụ nào.</p>
            </div>
          ) : null}

          {step === 4 ? (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-muted-foreground">Lưu hồ sơ. Sau khi lưu, hồ sơ xuất hiện ở mục Hồ sơ của tôi.</p>
              <Button variant="primary" loading={create.isPending} disabled={!sampleId} onClick={save}>Lưu hồ sơ giọng</Button>
            </div>
          ) : null}

          {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}

          <div className="flex justify-between gap-2 pt-1">
            <Button variant="ghost" onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={step === 0}>Quay lại</Button>
            {step < 4 ? <Button variant="primary" onClick={() => setStep((s) => s + 1)} disabled={!canNext || (step === 1 && !sampleId)}>Tiếp</Button> : null}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
