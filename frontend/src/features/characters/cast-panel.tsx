"use client";
import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Button, Field, Input, InlineAlert, Badge } from "@/components/ui";
import { api, unwrap } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { displayName, defaultSentence } from "@/features/voices/names";
import { useCast, useCastJob, type CharacterOut, type RoleCast } from "./api";

const AUDITION_MAX = 3;

/**
 * "Tự chọn giọng". Rules answer at once and explain each choice. Audition (when this machine can
 * run it) is a background job that scores each candidate on the real lines. Locked characters
 * are never changed. Applying writes one character at a time, each with the latest revision.
 */
export function CastPanel({
  characters, revision, voices, audition, onApplied,
}: {
  characters: CharacterOut[];
  revision: number;
  voices: { id: string; name: string }[];
  audition: { ready: boolean; reason: string; action: string } | undefined;
  onApplied: () => void;
}) {
  const qc = useQueryClient();
  const cast = useCast();
  const [rules, setRules] = React.useState<RoleCast[] | null>(null);
  const [mode, setMode] = React.useState<"rules" | "audition" | null>(null);
  const [jobId, setJobId] = React.useState<string | null>(null);
  const [sample, setSample] = React.useState(() => defaultSentence("vi"));
  const [error, setError] = React.useState<string | null>(null);
  const [applying, setApplying] = React.useState(false);
  const job = useCastJob(jobId);
  const auditionRoles = job.data?.state === "done" ? job.data.roles : null;
  const results = auditionRoles ?? rules ?? null;

  const nameOf = (id: string | null | undefined) => {
    if (!id) return "Chưa có giọng";
    const v = voices.find((x) => x.id === id);
    return v ? displayName(v) : "Giọng không còn trong danh sách";
  };
  const characterFor = (role: RoleCast) => characters.find((c) => c.id === role.character_id) ?? null;

  const runRules = () => {
    setError(null);
    setMode("rules");
    setJobId(null);
    cast.mutate(
      { roles: characters.map((c) => ({ character_id: c.id, traits: c.traits, lines: [] })), context: "", mode: "rules" },
      {
        onSuccess: (out) => {
          if ("roles" in out) setRules(out.roles);
        },
        onError: (err) => setError(explain(err)),
      },
    );
  };

  const runAudition = () => {
    setError(null);
    setMode("audition");
    setRules(null);
    const roles = characters.filter((c) => !c.locked).slice(0, AUDITION_MAX);
    cast.mutate(
      { roles: roles.map((c) => ({ character_id: c.id, traits: c.traits, lines: [sample.trim()] })), context: "", mode: "audition" },
      {
        onSuccess: (out) => {
          if ("job_id" in out) setJobId(out.job_id);
        },
        onError: (err) => setError(explain(err)),
      },
    );
  };

  const changes = (results ?? []).filter((r) => {
    const c = characterFor(r);
    return c !== null && !c.locked && r.voice_id !== c.voice_id;
  });

  const apply = async () => {
    setApplying(true);
    setError(null);
    let rev = revision;
    try {
      for (const r of changes) {
        const c = characterFor(r);
        if (!c) continue;
        await unwrap(api.PATCH("/api/v1/studio/characters/{character_id}", { params: { path: { character_id: c.id } }, body: { revision: rev, voice_id: r.voice_id } }));
        // Each write bumps the revision; read the latest before the next one.
        const latest = await unwrap(api.GET("/api/v1/studio/characters"));
        rev = latest.revision;
      }
      await qc.invalidateQueries({ queryKey: ["characters"] });
      setRules(null);
      setJobId(null);
      setMode(null);
      onApplied();
    } catch (err) {
      setError(explain(err));
      await qc.invalidateQueries({ queryKey: ["characters"] });
    } finally {
      setApplying(false);
    }
  };

  const auditionBusy = mode === "audition" && (cast.isPending || (jobId !== null && !["done", "failed", "cancelled", "interrupted"].includes(job.data?.state ?? "")));
  const jobError = job.data && ["failed", "cancelled", "interrupted"].includes(job.data.state) ? job.data.error || "Không thử giọng được. Kiểm tra máy rồi thử lại." : null;

  return (
    <div className="flex min-w-0 flex-col gap-5 px-4 py-5 sm:px-6">
      <div className="flex flex-col gap-1">
        <h2 className="text-lg font-semibold text-foreground">Tự chọn giọng</h2>
        <p className="text-sm text-muted-foreground">Chọn giọng cho từng nhân vật theo tính cách. Nhân vật đã khóa giọng không bị đổi.</p>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button variant="primary" loading={cast.isPending && mode === "rules"} disabled={characters.length === 0} onClick={runRules}>Chọn theo quy tắc</Button>
      </div>

      <div className="flex flex-col gap-2 border-t border-border pt-4">
        <span className="text-sm font-medium text-foreground">Thử giọng bằng máy</span>
        <p className="text-xs text-muted-foreground">Đọc một câu bằng từng giọng rồi chấm điểm. Chạy nền, tối đa {AUDITION_MAX} nhân vật chưa khóa.</p>
        <Field id="cast-sample" label="Câu để thử">
          {(p) => <Input id={p.id} aria-describedby={p.describedBy} value={sample} maxLength={200} onChange={(e) => setSample(e.target.value)} />}
        </Field>
        {audition && !audition.ready ? (
          <InlineAlert tone="warning" title={audition.reason}>{audition.action}</InlineAlert>
        ) : null}
        <Button variant="secondary" loading={auditionBusy} disabled={audition ? !audition.ready : false} onClick={runAudition} className="self-start">
          {auditionBusy ? "Đang thử giọng" : "Thử giọng bằng máy"}
        </Button>
        {jobError ? <InlineAlert tone="danger">{jobError}</InlineAlert> : null}
      </div>

      {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}

      {results ? (
        <div className="flex flex-col gap-3 border-t border-border pt-4">
          <span className="text-sm font-medium text-foreground">{mode === "audition" ? "Kết quả thử giọng" : "Kết quả theo quy tắc"}</span>
          <ul className="flex flex-col divide-y divide-border">
            {results.map((r) => {
              const c = characterFor(r);
              const unchanged = c ? r.voice_id === c.voice_id : false;
              return (
                <li key={`${r.role_index}-${r.character_id ?? r.role_index}`} className="flex flex-col gap-1 py-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-medium text-foreground">{c?.name ?? "Nhân vật"}</span>
                    <span className="text-sm text-secondary-foreground">{nameOf(r.voice_id)}</span>
                    {c?.locked ? <Badge tone="neutral">Đã khóa, không đổi</Badge> : unchanged ? <Badge tone="neutral">Giữ nguyên</Badge> : null}
                  </div>
                  <p className="text-xs leading-5 text-muted-foreground">{r.reason}</p>
                </li>
              );
            })}
          </ul>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="primary" loading={applying} disabled={changes.length === 0} onClick={() => void apply()}>
              {changes.length === 0 ? "Không có thay đổi" : `Dùng kết quả (${changes.length} nhân vật)`}
            </Button>
            <Button variant="ghost" onClick={() => { setRules(null); setJobId(null); setMode(null); }}>Bỏ kết quả</Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function explain(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === "revision_conflict") return "Danh sách nhân vật vừa đổi ở nơi khác. Tải lại rồi chọn lại.";
    return [err.message, err.hint].filter(Boolean).join(" ");
  }
  return "Không tự chọn giọng được. Kiểm tra máy chủ rồi thử lại.";
}
