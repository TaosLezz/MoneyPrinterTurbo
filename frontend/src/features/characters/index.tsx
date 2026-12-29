"use client";
import * as React from "react";
import { Plus, Sparkles, Trash2, Lock, Unlock } from "lucide-react";
import { Button, Input, Textarea, Field, Switch, Sheet, SheetContent, ConfirmDialog, InlineAlert, EmptyState, ErrorState, Skeleton, Badge } from "@/components/ui";
import { PageWorkspace } from "@/components/layout/page";
import { cn } from "@/lib/utils/cn";
import { VoicePicker } from "@/features/voices/voice-picker";
import { useAllVoices, type VoiceOut } from "@/features/voices/api";
import { displayName } from "@/features/voices/names";
import { usePhone } from "@/features/voices/use-phone";
import { useCharacters, useDeleteCharacter, useSaveCharacter, isRevisionConflict, type CharacterOut } from "./api";
import { CastPanel } from "./cast-panel";

type Draft = { name: string; role: string; personality: string; traitsText: string; voice_id: string | null; locked: boolean };
type View = { kind: "none" } | { kind: "edit"; id: string | null } | { kind: "cast" };

const EMPTY: Draft = { name: "", role: "", personality: "", traitsText: "", voice_id: null, locked: false };

/** Plain names of the engines that can read a character, as the server reports them. */
const USED_BY: Record<string, string> = { sitcom: "phim sitcom", creative: "video sáng tạo" };

function draftOf(c: CharacterOut): Draft {
  return { name: c.name, role: c.role, personality: c.personality, traitsText: c.traits.join(", "), voice_id: c.voice_id ?? null, locked: c.locked };
}

function traitsOf(text: string): string[] {
  return text.split(/[,;\n]/).map((t) => t.trim()).filter(Boolean).slice(0, 12);
}

/**
 * The user's cast: characters with a role, a personality in plain words and a voice.
 * Two panes (list | editor); on phones the editor opens as a sheet. Every save carries the list
 * revision, so a change made elsewhere is refused (409) and shown, never overwritten.
 */
export function CharactersPage() {
  const list = useCharacters();
  const voices = useAllVoices();
  const [view, setView] = React.useState<View>({ kind: "none" });
  const [notice, setNotice] = React.useState<string | null>(null);
  const phone = usePhone();
  const items = list.data?.items ?? [];
  const selected = view.kind === "edit" && view.id ? items.find((c) => c.id === view.id) ?? null : null;
  const voiceName = (id: string | null | undefined) => {
    if (!id) return null;
    const v = voices.data?.items.find((x) => x.id === id);
    return v ? displayName(v) : id;
  };

  const pane = view.kind === "cast" ? (
    <CastPanel
      characters={items}
      revision={list.data?.revision ?? 0}
      voices={voices.data?.items ?? []}
      audition={list.data?.audition}
      onApplied={() => setNotice("Đã dùng kết quả tự chọn giọng.")}
    />
  ) : view.kind === "edit" ? (
    <Editor
      key={view.id ?? "new"}
      character={selected}
      revision={list.data?.revision ?? 0}
      voices={voices.data?.items ?? []}
      onSaved={(text) => {
        setNotice(text);
        setView({ kind: "none" });
      }}
      onDeleted={() => {
        setNotice("Đã xóa nhân vật.");
        setView({ kind: "none" });
      }}
      onReload={() => void list.refetch()}
    />
  ) : (
    <div className="flex h-full min-h-64 items-center justify-center p-6 text-sm text-muted-foreground">Chọn một nhân vật để sửa, hoặc thêm nhân vật mới.</div>
  );

  return (
    <PageWorkspace>
      <div className="flex min-h-0 flex-1 flex-col lg:h-[calc(100dvh-3.5rem)]">
        {notice ? (
          <div className="px-4 pt-3 sm:px-6">
            <InlineAlert tone="info">{notice}</InlineAlert>
          </div>
        ) : null}
        <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[20rem_minmax(0,1fr)]">
          <aside className="flex min-h-0 flex-col gap-3 border-b border-border px-4 py-4 sm:px-6 lg:border-r lg:border-b-0" aria-label="Danh sách nhân vật">
            <div className="flex flex-wrap gap-2">
              <Button variant="primary" size="sm" icon={<Plus aria-hidden />} onClick={() => { setNotice(null); setView({ kind: "edit", id: null }); }}>Thêm nhân vật</Button>
              <Button variant="secondary" size="sm" icon={<Sparkles aria-hidden />} onClick={() => { setNotice(null); setView({ kind: "cast" }); }} disabled={items.length === 0}>Tự chọn giọng</Button>
            </div>
            {list.isPending ? (
              <div className="flex flex-col gap-2" aria-label="Đang tải nhân vật">
                {Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-14 w-full" />)}
              </div>
            ) : list.isError ? (
              <ErrorState title="Không tải được danh sách nhân vật" cause="Máy chủ chưa trả lời." hint="Kiểm tra máy chủ rồi thử lại." onRetry={() => void list.refetch()} />
            ) : items.length === 0 ? (
              <EmptyState title="Chưa có nhân vật nào" description="Nhân vật giữ tên, tính cách và giọng đọc để dùng cho nhiều video." action={<Button size="sm" variant="primary" onClick={() => setView({ kind: "edit", id: null })}>Thêm nhân vật</Button>} />
            ) : (
              <ul className="flex flex-col" role="list" aria-label="Danh sách nhân vật">
                {items.map((c) => {
                  const on = view.kind === "edit" && view.id === c.id;
                  return (
                    <li key={c.id}>
                      <button
                        type="button"
                        aria-current={on ? "true" : undefined}
                        onClick={() => { setNotice(null); setView({ kind: "edit", id: c.id }); }}
                        className={cn("relative flex w-full min-w-0 flex-col gap-0.5 rounded-md px-3 py-2.5 text-left", on ? "bg-surface before:absolute before:inset-y-2 before:left-0 before:w-0.5 before:rounded-full before:bg-accent" : "hover:bg-hover")}
                      >
                        <span className="flex min-w-0 items-center gap-2">
                          <span className="truncate text-sm font-medium text-foreground">{c.name}</span>
                          {c.locked ? <Lock aria-label="Đã khóa giọng" className="size-3.5 shrink-0 text-muted-foreground" /> : null}
                        </span>
                        <span className="truncate text-xs text-muted-foreground">{[c.role, voiceName(c.voice_id) ?? "Chưa có giọng"].filter(Boolean).join(" · ")}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </aside>

          {phone ? (
            <Sheet open={view.kind !== "none"} onOpenChange={(o) => { if (!o) setView({ kind: "none" }); }}>
              <SheetContent title={view.kind === "cast" ? "Tự chọn giọng" : view.kind === "edit" && view.id === null ? "Nhân vật mới" : selected?.name ?? "Nhân vật"}>
                {pane}
              </SheetContent>
            </Sheet>
          ) : (
            <section className="min-h-0 min-w-0 overflow-y-auto" aria-label="Chi tiết nhân vật">{pane}</section>
          )}
        </div>
      </div>
    </PageWorkspace>
  );
}

function Editor({
  character, revision, voices, onSaved, onDeleted, onReload,
}: {
  character: CharacterOut | null;
  revision: number;
  voices: VoiceOut[];
  onSaved: (text: string) => void;
  onDeleted: () => void;
  onReload: () => void;
}) {
  const [draft, setDraft] = React.useState<Draft>(character ? draftOf(character) : EMPTY);
  const [error, setError] = React.useState<string | null>(null);
  const [conflict, setConflict] = React.useState(false);
  const [confirmDelete, setConfirmDelete] = React.useState(false);
  const save = useSaveCharacter();
  const del = useDeleteCharacter();
  const builtIn = character?.built_in ?? false;
  const dirty = character ? JSON.stringify(draftOf(character)) !== JSON.stringify(draft) : draft.name.trim().length > 0;

  const submit = () => {
    setError(null);
    setConflict(false);
    const fields = {
      name: draft.name.trim(),
      role: draft.role.trim(),
      personality: draft.personality.trim(),
      traits: traitsOf(draft.traitsText),
      voice_id: draft.voice_id,
      locked: draft.locked,
    };
    save.mutate(
      { id: character?.id ?? null, revision, fields },
      {
        onSuccess: () => onSaved(character ? "Đã lưu nhân vật." : "Đã thêm nhân vật."),
        onError: (err) => {
          if (isRevisionConflict(err)) setConflict(true);
          else setError("Không lưu được nhân vật. Kiểm tra tên rồi thử lại.");
        },
      },
    );
  };

  return (
    <div className="flex min-w-0 flex-col gap-5 px-4 py-5 sm:px-6">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-foreground">{character ? character.name : "Nhân vật mới"}</h2>
        {builtIn ? <Badge tone="neutral">Có sẵn</Badge> : null}
      </div>

      {conflict ? (
        <InlineAlert tone="warning" title="Danh sách vừa được sửa ở nơi khác">
          <div className="flex flex-col gap-2">
            <span>Thay đổi của bạn chưa được lưu, để tránh ghi đè. Tải lại để thấy bản mới rồi sửa lại.</span>
            <Button size="sm" variant="secondary" className="self-start" onClick={() => { onReload(); setConflict(false); }}>Tải lại</Button>
          </div>
        </InlineAlert>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="char-name" label="Tên">
          {(p) => <Input id={p.id} aria-describedby={p.describedBy} value={draft.name} maxLength={80} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />}
        </Field>
        <Field id="char-role" label="Vai" hint="Ví dụ: người bố, người dẫn chuyện">
          {(p) => <Input id={p.id} aria-describedby={p.describedBy} value={draft.role} maxLength={80} onChange={(e) => setDraft({ ...draft, role: e.target.value })} />}
        </Field>
      </div>
      <Field id="char-personality" label="Tính cách" hint="Viết bằng lời thường, vài câu.">
        {(p) => <Textarea id={p.id} aria-describedby={p.describedBy} rows={3} maxLength={300} value={draft.personality} onChange={(e) => setDraft({ ...draft, personality: e.target.value })} />}
      </Field>
      <Field id="char-traits" label="Đặc điểm giọng" hint="Cách nhau bằng dấu phẩy, ví dụ: ấm, chậm, trầm">
        {(p) => <Input id={p.id} aria-describedby={p.describedBy} value={draft.traitsText} onChange={(e) => setDraft({ ...draft, traitsText: e.target.value })} />}
      </Field>

      <div className="flex flex-col gap-2">
        <span className="text-sm font-medium text-foreground">Giọng</span>
        <VoicePicker
          id="char-voice"
          label="Chọn giọng cho nhân vật"
          value={draft.voice_id}
          onChange={(voiceId) => setDraft({ ...draft, voice_id: voiceId })}
          placeholder="Chưa chọn giọng"
        />
        {draft.voice_id && !voices.some((v) => v.id === draft.voice_id) ? (
          <p className="text-xs text-muted-foreground">Giọng đã chọn không còn trong danh sách giọng trên máy này. Chọn giọng khác.</p>
        ) : null}
        <div className="flex items-start justify-between gap-4 pt-1">
          <div className="flex flex-col gap-0.5">
            <label htmlFor="char-lock" className="flex items-center gap-2 text-sm text-foreground">
              {draft.locked ? <Lock aria-hidden className="size-3.5" /> : <Unlock aria-hidden className="size-3.5 text-muted-foreground" />}
              Khóa giọng
            </label>
            <span className="text-xs text-muted-foreground">Khi khóa, “Tự chọn giọng” không đổi giọng của nhân vật này.</span>
          </div>
          <Switch id="char-lock" checked={draft.locked} onCheckedChange={(c) => setDraft({ ...draft, locked: c === true })} aria-label="Khóa giọng" />
        </div>
      </div>

      {character ? (
        <p className="text-xs leading-5 text-muted-foreground">
          {character.used_by && character.used_by.length > 0
            ? `Đang được dùng bởi: ${character.used_by.map((e) => USED_BY[e] ?? e).join(", ")}.`
            : "Chưa có phần nào của máy đọc nhân vật này. Khóa giọng chỉ áp dụng cho “Tự chọn giọng”."}
        </p>
      ) : null}

      {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}

      <div className="flex flex-wrap items-center gap-2 border-t border-border pt-4">
        <Button variant="primary" loading={save.isPending} disabled={draft.name.trim().length === 0 || !dirty} onClick={submit}>
          {character ? "Lưu thay đổi" : "Thêm nhân vật"}
        </Button>
        {character && !builtIn ? (
          <Button variant="ghost" className="text-danger" icon={<Trash2 aria-hidden />} onClick={() => setConfirmDelete(true)}>Xóa nhân vật</Button>
        ) : null}
        {builtIn ? <span className="text-xs text-muted-foreground">Nhân vật có sẵn không xóa được. Vẫn có thể sửa và đổi giọng.</span> : null}
      </div>

      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={`Xóa “${character?.name ?? ""}”?`}
        description="Nhân vật và giọng đã gán sẽ bị bỏ khỏi danh sách. Giọng đọc và video đã làm không bị xóa."
        confirmLabel="Xóa nhân vật"
        danger
        loading={del.isPending}
        onConfirm={() => {
          if (!character) return;
          del.mutate(
            { id: character.id, revision },
            {
              onSuccess: () => { setConfirmDelete(false); onDeleted(); },
              onError: (err) => {
                setConfirmDelete(false);
                if (isRevisionConflict(err)) setConflict(true);
                else setError("Không xóa được nhân vật. Thử lại sau.");
              },
            },
          );
        }}
      />
    </div>
  );
}
