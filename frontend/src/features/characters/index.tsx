"use client";
import { mutationErrorText } from "@/features/mutation-error";
import * as React from "react";
import { Pencil, Play, Plus, Sparkles, Trash2, Lock, Unlock } from "lucide-react";
import { AudioPlayer, Button, Input, Textarea, Field, Switch, Sheet, SheetContent, ConfirmDialog, InlineAlert, EmptyState, ErrorState, Skeleton, Badge } from "@/components/ui";
import { PageWorkspace } from "@/components/layout/page";
import { cn } from "@/lib/utils/cn";
import { VoicePicker } from "@/features/voices/voice-picker";
import { useAllVoices, type VoiceOut } from "@/features/voices/api";
import { displayName, defaultSentence } from "@/features/voices/names";
import { ConsentPrompt } from "@/features/voices/consent";
import { useVoicePreview } from "@/features/voices/preview";
import { usePhone } from "@/features/voices/use-phone";
import { useCharacters, useDeleteCharacter, useSaveCharacter, isRevisionConflict, type CharacterOut } from "./api";
import { CastPanel } from "./cast-panel";
import { useT } from "@/i18n";
import { messages } from "./messages";

type Draft = { name: string; role: string; personality: string; traitsText: string; voice_id: string | null; locked: boolean };
type View = { kind: "none" } | { kind: "edit"; id: string | null } | { kind: "cast" };

const EMPTY: Draft = { name: "", role: "", personality: "", traitsText: "", voice_id: null, locked: false };

/** Plain names of the engines that can read a character, as the server reports them. */
const USED_BY: Record<string, "usedSitcom" | "usedCreative"> = { sitcom: "usedSitcom", creative: "usedCreative" };

function draftOf(c: CharacterOut): Draft {
  return { name: c.name, role: c.role, personality: c.personality, traitsText: c.traits.join(", "), voice_id: c.voice_id ?? null, locked: c.locked };
}

function traitsOf(text: string): string[] {
  return text.split(/[,;\n]/).map((t) => t.trim()).filter(Boolean).slice(0, 12);
}

/**
 * What the character is, read at a glance: name, voice with a preview, personality, and where it is used.
 * Changing anything goes through "Sửa", which opens the form.
 */
function CharacterView({ character, voice, onEdit }: { character: CharacterOut; voice: VoiceOut | undefined; onEdit: () => void }) {
  const t = useT(messages);
  const preview = useVoicePreview(defaultSentence(voice?.language));
  return (
    <div className="flex min-w-0 max-w-2xl flex-col gap-6 px-4 py-5 sm:px-6">
      <header className="flex flex-col gap-1">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-foreground">
          {character.name}
          {character.locked ? <Lock aria-label={t("voiceLocked")} className="size-3.5 text-muted-foreground" /> : null}
        </h2>
        {character.role ? <p className="text-sm text-muted-foreground">{character.role}</p> : null}
      </header>

      <section aria-label={t("voice")} className="flex flex-col gap-3 border-t border-border pt-5">
        <h3 className="text-sm font-medium text-foreground">{t("voice")}</h3>
        {voice ? (
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-sm text-foreground">{displayName(voice)}</span>
            <Button variant="secondary" size="sm" icon={<Play aria-hidden />} loading={preview.state === "making"} onClick={() => preview.play(voice)}>
              {t("listen")}
            </Button>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">{character.voice_id ? t("pickedGone") : t("noVoicePicked")}</p>
        )}
        {preview.gate.request ? <ConsentPrompt request={preview.gate.request} onConfirm={preview.gate.confirm} onCancel={preview.gate.cancel} /> : null}
        {preview.media ? <AudioPlayer key={preview.media.url} media={preview.media} variant="row" autoPlay onEnded={preview.stop} /> : null}
        {preview.error ? <p className="text-sm text-danger">{preview.error}</p> : null}
      </section>

      {character.personality ? (
        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-medium text-foreground">{t("personality")}</h3>
          <p className="text-sm leading-6 whitespace-pre-line text-secondary-foreground">{character.personality}</p>
        </section>
      ) : null}
      {character.traits.length > 0 ? (
        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-medium text-foreground">{t("traits")}</h3>
          <p className="text-sm text-secondary-foreground">{character.traits.join(", ")}</p>
        </section>
      ) : null}

      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-medium text-foreground">{t("usedHeading")}</h3>
        <p className="text-sm leading-6 text-muted-foreground">
          {character.used_by && character.used_by.length > 0
            ? t("usedBy", { names: character.used_by.map((e) => (USED_BY[e] ? t(USED_BY[e]) : e)).join(", ") })
            : t("notUsed")}
        </p>
      </section>

      <div className="flex flex-wrap items-center gap-2 border-t border-border pt-4">
        <Button variant="secondary" icon={<Pencil aria-hidden />} onClick={onEdit}>{t("edit")}</Button>
        {character.built_in ? <span className="text-xs text-muted-foreground">{t("builtInHint")}</span> : null}
      </div>
    </div>
  );
}

/**
 * The user's cast: characters with a role, a personality in plain words and a voice.
 * Two panes (list | editor); on phones the editor opens as a sheet. Every save carries the list
 * revision, so a change made elsewhere is refused (409) and shown, never overwritten.
 */
export function CharactersPage() {
  const t = useT(messages);
  const list = useCharacters();
  const voices = useAllVoices();
  const [view, setView] = React.useState<View>({ kind: "none" });
  const [editingFor, setEditingFor] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);
  const phone = usePhone();
  const items = list.data?.items ?? [];
  // Wide screens: the first character is open at once, so the right pane is never empty.
  const current: View = view.kind === "none" && !phone && items.length > 0 ? { kind: "edit", id: items[0].id } : view;
  const selected = current.kind === "edit" && current.id ? items.find((c) => c.id === current.id) ?? null : null;
  const editing = current.kind === "edit" && (current.id === null || editingFor === current.id);
  const voiceName = (id: string | null | undefined) => {
    if (!id) return null;
    const v = voices.data?.items.find((x) => x.id === id);
    return v ? displayName(v) : id;
  };

  const pane = current.kind === "cast" ? (
    <CastPanel
      characters={items}
      revision={list.data?.revision ?? 0}
      voices={voices.data?.items ?? []}
      audition={list.data?.audition}
      onApplied={() => setNotice(t("castApplied"))}
    />
  ) : current.kind === "edit" && selected && !editing ? (
    <CharacterView
      key={`view-${selected.id}`}
      character={selected}
      voice={selected.voice_id ? voices.data?.items.find((v) => v.id === selected.voice_id) : undefined}
      onEdit={() => setEditingFor(selected.id)}
    />
  ) : current.kind === "edit" ? (
    <Editor
      key={current.id ?? "new"}
      character={selected}
      revision={list.data?.revision ?? 0}
      voices={voices.data?.items ?? []}
      onSaved={(text, id) => {
        setNotice(text);
        setEditingFor(null);
        setView(id ? { kind: "edit", id } : { kind: "none" });
      }}
      onDeleted={() => {
        setNotice(t("deleted"));
        setEditingFor(null);
        setView({ kind: "none" });
      }}
      onReload={() => void list.refetch()}
    />
  ) : (
    <div className="flex h-full min-h-64 items-center justify-center p-6 text-sm text-muted-foreground">{t("pickOne")}</div>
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
          <aside className="flex min-h-0 flex-col gap-3 border-b border-border px-4 py-4 sm:px-6 lg:border-r lg:border-b-0" aria-label={t("listLabel")}>
            <div className="flex flex-wrap items-center gap-1">
              <Button variant="primary" size="sm" icon={<Plus aria-hidden />} onClick={() => { setNotice(null); setEditingFor(null); setView({ kind: "edit", id: null }); }}>{t("add")}</Button>
              <Button variant="ghost" size="sm" icon={<Sparkles aria-hidden />} onClick={() => { setNotice(null); setEditingFor(null); setView({ kind: "cast" }); }} disabled={items.length === 0}>{t("autoCast")}</Button>
            </div>
            {list.isPending ? (
              <div className="flex flex-col gap-2" aria-label={t("loading")}>
                {Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-14 w-full" />)}
              </div>
            ) : list.isError ? (
              <ErrorState title={t("loadError")} cause={t("noAnswer")} hint={t("noAnswerHint")} onRetry={() => void list.refetch()} />
            ) : items.length === 0 ? (
              <EmptyState title={t("emptyTitle")} description={t("emptyText")} action={<Button size="sm" variant="primary" onClick={() => setView({ kind: "edit", id: null })}>{t("add")}</Button>} />
            ) : (
              <ul className="flex flex-col" role="list" aria-label={t("listLabel")}>
                {items.map((c) => {
                  const on = current.kind === "edit" && current.id === c.id;
                  return (
                    <li key={c.id}>
                      <button
                        type="button"
                        aria-current={on ? "true" : undefined}
                        onClick={() => { setNotice(null); setEditingFor(null); setView({ kind: "edit", id: c.id }); }}
                        className={cn("relative flex w-full min-w-0 flex-col gap-0.5 rounded-md px-3 py-2.5 text-left", on ? "bg-surface before:absolute before:inset-y-2 before:left-0 before:w-0.5 before:rounded-full before:bg-accent" : "hover:bg-hover")}
                      >
                        <span className="flex min-w-0 items-center gap-2">
                          <span className="truncate text-sm font-medium text-foreground">{c.name}</span>
                          {c.locked ? <Lock aria-label={t("voiceLocked")} className="size-3.5 shrink-0 text-muted-foreground" /> : null}
                        </span>
                        <span className="truncate text-xs text-muted-foreground">{[c.role, voiceName(c.voice_id) ?? t("noVoice")].filter(Boolean).join(" · ")}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </aside>

          {phone ? (
            <Sheet open={current.kind !== "none"} onOpenChange={(o) => { if (!o) { setEditingFor(null); setView({ kind: "none" }); } }}>
              <SheetContent title={current.kind === "cast" ? t("autoCast") : current.kind === "edit" && current.id === null ? t("newCharacter") : selected?.name ?? t("character")}>
                {pane}
              </SheetContent>
            </Sheet>
          ) : (
            <section className="min-h-0 min-w-0 overflow-y-auto" aria-label={t("details")}>{pane}</section>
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
  onSaved: (text: string, id: string | null) => void;
  onDeleted: () => void;
  onReload: () => void;
}) {
  const t = useT(messages);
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
        onSuccess: (out) => onSaved(character ? t("saved") : t("added"), character?.id ?? (out as { id?: string } | undefined)?.id ?? null),
        onError: (err) => {
          if (isRevisionConflict(err)) setConflict(true);
          else setError(mutationErrorText(err));
        },
      },
    );
  };

  return (
    <div className="flex min-w-0 max-w-2xl flex-col gap-5 px-4 py-5 sm:px-6">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-foreground">{character ? character.name : t("newCharacter")}</h2>
        {builtIn ? <Badge tone="neutral">{t("builtIn")}</Badge> : null}
      </div>

      {conflict ? (
        <InlineAlert tone="warning" title={t("conflictTitle")}>
          <div className="flex flex-col gap-2">
            <span>{t("conflictText")}</span>
            <Button size="sm" variant="secondary" className="self-start" onClick={() => { onReload(); setConflict(false); }}>{t("reload")}</Button>
          </div>
        </InlineAlert>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="char-name" label={t("name")}>
          {(p) => <Input id={p.id} aria-describedby={p.describedBy} value={draft.name} maxLength={80} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />}
        </Field>
        <Field id="char-role" label={t("role")} hint={t("roleHint")}>
          {(p) => <Input id={p.id} aria-describedby={p.describedBy} value={draft.role} maxLength={80} onChange={(e) => setDraft({ ...draft, role: e.target.value })} />}
        </Field>
      </div>
      <Field id="char-personality" label={t("personality")} hint={t("personalityHint")}>
        {(p) => <Textarea id={p.id} aria-describedby={p.describedBy} rows={3} maxLength={300} value={draft.personality} onChange={(e) => setDraft({ ...draft, personality: e.target.value })} />}
      </Field>
      <Field id="char-traits" label={t("traits")} hint={t("traitsHint")}>
        {(p) => <Input id={p.id} aria-describedby={p.describedBy} value={draft.traitsText} onChange={(e) => setDraft({ ...draft, traitsText: e.target.value })} />}
      </Field>

      <div className="flex flex-col gap-2">
        <span className="text-sm font-medium text-foreground">{t("voice")}</span>
        <VoicePicker
          id="char-voice"
          label={t("pickVoice")}
          value={draft.voice_id}
          onChange={(voiceId) => setDraft({ ...draft, voice_id: voiceId })}
          placeholder={t("noVoicePicked")}
        />
        {draft.voice_id && !voices.some((v) => v.id === draft.voice_id) ? (
          <p className="text-xs text-muted-foreground">{t("pickedGone")}</p>
        ) : null}
        <div className="flex items-start justify-between gap-4 pt-1">
          <div className="flex flex-col gap-0.5">
            <label htmlFor="char-lock" className="flex items-center gap-2 text-sm text-foreground">
              {draft.locked ? <Lock aria-hidden className="size-3.5" /> : <Unlock aria-hidden className="size-3.5 text-muted-foreground" />}
              {t("lockVoice")}
            </label>
            <span className="text-xs text-muted-foreground">{t("lockHint")}</span>
          </div>
          <Switch id="char-lock" checked={draft.locked} onCheckedChange={(c) => setDraft({ ...draft, locked: c === true })} aria-label={t("lockVoice")} />
        </div>
      </div>

      {error ? <InlineAlert tone="danger">{error}</InlineAlert> : null}

      <div className="flex flex-wrap items-center gap-2 border-t border-border pt-4">
        <Button variant="primary" loading={save.isPending} disabled={draft.name.trim().length === 0 || !dirty} onClick={submit}>
          {character ? t("save") : t("add")}
        </Button>
        {character && !builtIn ? (
          <Button variant="ghost" className="text-danger" icon={<Trash2 aria-hidden />} onClick={() => setConfirmDelete(true)}>{t("remove")}</Button>
        ) : null}
        {builtIn ? <span className="text-xs text-muted-foreground">{t("builtInHint")}</span> : null}
      </div>

      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={t("removeTitle", { name: character?.name ?? "" })}
        description={t("removeText")}
        confirmLabel={t("remove")}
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
                else setError(mutationErrorText(err));
              },
            },
          );
        }}
      />
    </div>
  );
}
