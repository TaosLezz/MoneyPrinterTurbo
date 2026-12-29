"use client";

import * as React from "react";
import { ArrowDown, ArrowUp, Plus, Trash2, Undo2, Clapperboard, PenLine, Mic } from "lucide-react";

import { CreateFrame, type MissingItem } from "@/components/layout/create-frame";
import { Button, InlineAlert, Textarea, Input, ErrorState, Skeleton, Panel, Dialog, DialogTrigger, DialogContent, Select } from "@/components/ui";
import { VoicePicker } from "@/features/voices/voice-picker";
import { JobProgress, VideoPlayer } from "@/components/ui/media";
import { useLocalDraft } from "@/hooks/use-local-draft";
import { useUndoable } from "@/hooks/use-undoable";
import { useCancelJob } from "@/lib/api/jobs";
import { api, unwrap } from "@/lib/api/client";
import { newLineId, dialogueProblem, lineProblem, problemText, parseDialogue, ROLE_INFO, EXAMPLE_TOPICS, MAX_LINES, toStoryPayload, type Line, type Role, addLine, deleteLine, moveLine, setRole, setText } from "./editor";
import {
  localOf,
  useEpisode,
  useEpisodeJob,
  useCharacterChoices,
  useEpisodes,
  useSitcomOptions,
  useStartEpisode,
  useStoryRun,
  useWriteStory,
  type CastMember,
  type CharacterItem,
  type SitcomOptions,
} from "./api";

type Draft = { topic: string; lines: Line[]; voices: (string | null)[]; characterIds?: (string | null)[] };
const DRAFT_KEY = "sitcom.draft";
const DRAFT_VERSION = 1;

function isDraft(value: unknown): value is Draft {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.topic === "string" &&
    Array.isArray(v.lines) &&
    v.lines.every((l) => l && typeof l === "object" && typeof (l as Line).text === "string" && [0, 1, 2].includes((l as Line).role)) &&
    Array.isArray(v.voices) &&
    v.voices.length === 3
  );
}

const EMPTY: Draft = { topic: "", lines: [], voices: [null, null, null], characterIds: [null, null, null] };

function readiness(options: SitcomOptions | undefined) {
  const blocked = (options?.readiness ?? []).filter((c) => !c.ok);
  return { blocked, writerReady: !blocked.some((c) => c.key === "ollama"), renderReady: blocked.length === 0 };
}

export function SitcomPage() {
  const options = useSitcomOptions();
  const episodes = useEpisodes();
  const draft = useLocalDraft<Draft>({ key: DRAFT_KEY, version: DRAFT_VERSION, initial: EMPTY, validate: isDraft });
  const history = useUndoable<Line[]>(draft.value.lines);
  const [runId, setRunId] = React.useState<string | null>(null);
  const [viewEpisode, setViewEpisode] = React.useState<string | null>(null);
  const [storyLocal, setStoryLocal] = React.useState<string | null>(null);
  const [pasteOpen, setPasteOpen] = React.useState(false);
  const [paste, setPaste] = React.useState("");
  const [notice, setNotice] = React.useState<string | null>(null);

  const writeStory = useWriteStory();
  const storyRun = useStoryRun(storyLocal);
  const start = useStartEpisode();
  const job = useEpisodeJob(runId);
  const cancel = useCancelJob();
  const episode = useEpisode(viewEpisode);
  const ready = readiness(options.data);
  const lines = history.value;
  const problem = dialogueProblem(lines);

  // The dialogue written by the local writer lands in the editor once, when the run returns it.
  const appliedStory = React.useRef<string | null>(null);
  React.useEffect(() => {
    const data = storyRun.data;
    if (!data || !data.dialogue || appliedStory.current === storyLocal) return;
    appliedStory.current = storyLocal;
    const next = data.dialogue.map((d) => ({ id: newLineId(), role: d.role as Role, text: d.text }));
    history.set(next);
    if (data.topic) draft.set((d) => ({ ...d, topic: data.topic ?? d.topic }));
    setNotice("Lời thoại đã được viết. Hãy đọc lại và sửa trước khi dựng.");
  }, [storyRun.data, storyLocal, history, draft]);

  // Opened from the scripts screen with ?script=<id>: the script's topic and lines fill the editor once.
  // Speakers map to the three roles in the order they first speak; more speakers share the last role.
  const openedScript = React.useRef<string | null>(null);
  React.useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("script");
    if (!id || openedScript.current === id) return;
    openedScript.current = id;
    void unwrap(api.GET("/api/v1/studio/scripts/{script_id}", { params: { path: { script_id: id } } }))
      .then((record) => {
        const roles = new Map<string, Role>();
        const next: Line[] = record.lines.map((line) => {
          const speaker = line.speaker ?? "";
          if (!roles.has(speaker)) roles.set(speaker, Math.min(roles.size, 2) as Role);
          return { id: newLineId(), role: roles.get(speaker) ?? 0, text: line.text };
        });
        history.set(next);
        draft.set((d) => ({ ...d, topic: record.topic || record.title || d.topic }));
        setNotice(`Đã mở kịch bản “${record.title}”. Đọc lại lời thoại trước khi dựng.`);
      })
      .catch(() => setNotice("Không mở được kịch bản này. Kiểm tra lại trong Kịch bản."));
  }, [draft, history]);

  // Keep the draft in step with the editor (topic and lines; never the photo or any key).
  React.useEffect(() => {
    draft.set((d) => ({ ...d, lines }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lines]);

  const castVoice = (role: number, voice: string | null) =>
    draft.set((d) => ({ ...d, voices: d.voices.map((v, i) => (i === role ? voice : v)) }));
  const castCharacter = (role: number, characterId: string | null) =>
    draft.set((d) => {
      const current = d.characterIds ?? [null, null, null];
      return { ...d, characterIds: current.map((c, i) => (i === role ? characterId : c)) };
    });
  const characterIds = draft.value.characterIds ?? [null, null, null];
  const characters = useCharacterChoices();

  function onWrite() {
    const topic = draft.value.topic.trim();
    if (!topic) return;
    const key = `sitcom-story-${Date.now()}`;
    writeStory.mutate(
      { topic, idempotency_key: key },
      { onSuccess: (job) => setStoryLocal(localOf(job.id)) },
    );
  }

  function onRender() {
    if (!ready.renderReady || problem) return;
    const useVoices = draft.value.voices.some(Boolean) ? draft.value.voices : null;
    // A character lock is sent only when one is chosen; without it the request is the same as before.
    const useCharacters = characterIds.some(Boolean) ? characterIds : null;
    const key = `sitcom-run-${Date.now()}`;
    start.mutate(
      {
        topic: draft.value.topic.trim(),
        story: toStoryPayload(lines),
        voices: useVoices,
        ...(useCharacters ? { character_ids: useCharacters } : {}),
        idempotency_key: key,
      },
      { onSuccess: (job) => { setRunId(job.id); setViewEpisode(null); setNotice(null); } },
    );
  }

  function onEditAgain(id: string) {
    setViewEpisode(id);
  }

  React.useEffect(() => {
    const e = episode.data;
    if (!e) return;
    history.set(e.dialogue.map((d) => ({ id: newLineId(), role: d.role as Role, text: d.text })));
    draft.set((d) => ({ ...d, topic: e.topic }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [episode.data]);

  const finished = job.data?.state === "done" ? job.data : null;
  const episodeId = finished?.outputs[0]?.name.replace(/\.mp4$/, "") ?? null;
  const shown = useEpisode(episodeId);

  const missing: MissingItem[] = [];
  if (!draft.value.topic.trim() && lines.length === 0) {
    missing.push({ id: "topic", text: "Nhập chủ đề hoặc dán lời thoại", onSelect: () => document.getElementById("sitcom-topic")?.focus() });
  }
  if (lines.length < 2 && lines.length > 0) {
    missing.push({ id: "lines", text: "Cần ít nhất hai câu.", onSelect: () => document.getElementById("sitcom-add-line")?.focus() });
  }
  if (problem && lines.length >= 2) {
    missing.push({ id: "problem", text: `Câu ${(problem.index ?? 0) + 1}: ${problemText(problem.problem!)}` });
  }
  if (!ready.renderReady) {
    for (const c of ready.blocked) missing.push({ id: c.key, text: `${c.label}: ${c.reason}` });
  }
  const speakers = new Set(lines.map((l) => l.role)).size;
  const made = [
    draft.value.topic.trim() ? `Chủ đề: ${draft.value.topic.trim()}` : null,
    `${lines.length} câu · ${speakers} nhân vật nói`,
    "Phim ba nhân vật, dựng trên máy này",
  ].filter((line): line is string => line !== null);
  const rendering = job.data && job.data.state !== "done";
  const missingVoices = (options.data?.cast ?? []).filter((m) => m.voices.length === 0);

  return (
    <CreateFrame
      intro="Viết một chủ đề, sửa lời thoại, rồi dựng phim ba nhân vật trên máy này."
      made={made}
      missing={missing}
      alerts={
        <>
          {!ready.renderReady ? (
            <InlineAlert tone="warning">
              <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span>Máy chưa dựng được phim. Bạn vẫn viết và sửa lời được.</span>
                <Dialog>
                  <DialogTrigger asChild>
                    <Button size="sm" variant="ghost">Xem cần cài gì</Button>
                  </DialogTrigger>
                  <DialogContent title="Cần cài gì để dựng phim" description="Mỗi mục nói rõ lý do và cách làm.">
                    <ul className="flex flex-col gap-3 text-sm">
                      {ready.blocked.map((c) => (
                        <li key={c.key}>
                          <span className="font-medium">{c.label}:</span> {c.reason} {c.action}
                        </li>
                      ))}
                    </ul>
                  </DialogContent>
                </Dialog>
              </span>
            </InlineAlert>
          ) : null}
          {notice ? <InlineAlert tone="success">{notice}</InlineAlert> : null}
          {viewEpisode && episode.data ? (
            <InlineAlert tone="info">Lời thoại của tập &quot;{episode.data.topic}&quot; đã mở để sửa. Bấm Dựng phim khi xong.</InlineAlert>
          ) : null}
        </>
      }
      action={
        <Button
          variant="primary"
          icon={<Mic className="size-4" />}
          onClick={onRender}
          disabled={!ready.renderReady || Boolean(problem) || start.isPending || lines.length === 0 || job.data?.state === "running" || job.data?.state === "queued"}
        >
          Dựng phim
        </Button>
      }
    >
      <div className="flex flex-col gap-10">
        <section aria-labelledby="sitcom-topic" className="flex flex-col gap-3">
          <h2 id="sitcom-topic" className="text-base font-medium">Chủ đề</h2>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Input
              id="sitcom-topic"
              aria-label="Chủ đề hội thoại"
              maxLength={80}
              placeholder="Ví dụ: Tại sao tiền mất giá?"
              value={draft.value.topic}
              onChange={(e) => draft.set((d) => ({ ...d, topic: e.target.value }))}
              className="w-full sm:flex-1"
            />
            <Button
              variant="secondary"
              icon={<PenLine className="size-4" />}
              onClick={onWrite}
              disabled={!draft.value.topic.trim() || !ready.writerReady || writeStory.isPending}
              title={!ready.writerReady ? "Cần Ollama với qwen3.5:4b để máy tự viết lời." : undefined}
            >
              Viết lời thoại
            </Button>
          </div>
          {!ready.writerReady ? (
            <p className="text-sm text-muted-foreground">Cần Ollama để máy viết lời. Bạn vẫn có thể tự viết hoặc dán lời thoại.</p>
          ) : null}
          <div className="flex flex-wrap gap-2">
            {EXAMPLE_TOPICS.map((topic) => (
              <Button key={topic} size="sm" variant="ghost" onClick={() => draft.set((d) => ({ ...d, topic }))}>
                {topic}
              </Button>
            ))}
          </div>
          {storyRun.data && storyRun.data.dialogue === null && storyRun.data.job.state !== "done" ? (
            <JobProgress job={storyRun.data.job} variant="compact" />
          ) : null}
        </section>

        <section aria-labelledby="sitcom-cast" className="flex flex-col gap-3 border-t border-border pt-8">
          <h2 id="sitcom-cast" className="text-base font-medium">Nhân vật và giọng</h2>
          <div className="flex flex-col gap-5 sm:flex-row sm:flex-wrap sm:gap-6">
            {(options.data?.cast ?? []).map((member) => (
              <CastCell
                key={member.role}
                member={member}
                value={draft.value.voices[member.role] ?? null}
                onChange={(v) => castVoice(member.role, v)}
                characterId={characterIds[member.role] ?? null}
                characters={characters.data?.items ?? []}
                onCharacter={(id) => castCharacter(member.role, id)}
              />
            ))}
            {options.isPending ? <Skeleton className="h-9 w-full" /> : null}
            {options.isError ? <ErrorState title="Không tải được nhân vật" onRetry={() => options.refetch()} /> : null}
          </div>
          <p className="text-sm text-muted-foreground">
            Để &quot;Tự chọn giọng&quot; là máy tự chọn giọng theo lời thoại.
            {missingVoices.length > 0 ? (
              <> Chưa có giọng V3 trên máy cho {missingVoices.map((m) => ROLE_INFO[m.role as Role].name).join(", ")}.</>
            ) : null}
          </p>
        </section>

        <section aria-labelledby="sitcom-dialogue" className="flex flex-col gap-3 border-t border-border pt-8">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="sitcom-dialogue" className="text-base font-medium">Lời thoại</h2>
            <div className="flex gap-1">
              <Button size="sm" variant="ghost" icon={<Undo2 className="size-4" />} disabled={!history.canUndo} onClick={history.undo}>
                Hoàn tác
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setPasteOpen((o) => !o)}>
                {pasteOpen ? "Đóng ô dán" : "Dán lời thoại"}
              </Button>
            </div>
          </div>
          {pasteOpen ? (
            <div className="flex flex-col gap-2">
              <Textarea
                aria-label="Dán lời thoại"
                rows={5}
                placeholder={"Bố Bình: Con ơi, tiền sao mất giá?\nVinh: Tại lạm phát đó bố."}
                value={paste}
                onChange={(e) => setPaste(e.target.value)}
              />
              <div>
                <Button size="sm" variant="secondary" disabled={!paste.trim()} onClick={() => { history.set(parseDialogue(paste)); setPaste(""); setPasteOpen(false); }}>
                  Thay bằng lời đã dán
                </Button>
              </div>
            </div>
          ) : null}
          {lines.length === 0 ? (
            <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
              <span>Chưa có lời thoại. Viết bằng máy, dán từ bản có sẵn hoặc thêm từng câu.</span>
              <Button id="sitcom-add-line" size="sm" variant="secondary" icon={<Plus className="size-4" />} onClick={() => history.set(addLine(lines, 0, null))}>Thêm câu</Button>
            </div>
          ) : (
            <ol className="flex flex-col divide-y divide-border rounded-md border border-border" aria-label="Các câu thoại">
              {lines.map((line, index) => (
                <LineRow
                  key={line.id}
                  index={index}
                  total={lines.length}
                  line={line}
                  onRole={(role) => history.set(setRole(lines, index, role))}
                  onText={(text) => history.setTransient(setText(lines, index, text))}
                  onCommit={() => history.set((current) => current)}
                  onUp={() => history.set(moveLine(lines, index, -1))}
                  onDown={() => history.set(moveLine(lines, index, 1))}
                  onDelete={() => history.set(deleteLine(lines, index))}
                  onInsert={() => history.set(addLine(lines, line.role, index))}
                />
              ))}
            </ol>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <Button id="sitcom-add-line-bottom" size="sm" variant="ghost" icon={<Plus className="size-4" />} disabled={lines.length >= MAX_LINES} onClick={() => history.set(addLine(lines, 0, null))}>
              Thêm câu
            </Button>
            <span className="text-sm text-muted-foreground">{lines.length} câu · tối đa {MAX_LINES}</span>
          </div>
        </section>

        {(rendering || (job.data?.state === "failed" && job.data.problem) || shown.data?.video) ? (
          <section aria-label="Phim đang dựng" className="flex flex-col gap-3 border-t border-border pt-8">
            {job.data && job.data.state !== "done" ? (
              <div className="flex flex-col gap-3">
                <JobProgress job={job.data} />
                <div>
                  <Button variant="danger" size="sm" disabled={cancel.isPending} onClick={() => cancel.mutate(job.data!.id)}>
                    Dừng dựng phim
                  </Button>
                </div>
              </div>
            ) : null}
            {job.data?.state === "failed" && job.data.problem ? (
              <InlineAlert tone="danger" title={job.data.problem.message}>{job.data.problem.hint}</InlineAlert>
            ) : null}
            {shown.data?.video ? (
              <Panel className="flex flex-col gap-3 p-4">
                <VideoPlayer media={shown.data.video} label={shown.data.topic} />
                <div className="flex flex-wrap items-center gap-2">
                  <a className="text-sm underline" href={shown.data.video.download}>Tải phim MP4</a>
                  <Button variant="secondary" size="sm" icon={<Clapperboard className="size-4" />} onClick={() => onEditAgain(shown.data!.id)}>
                    Sửa lời và dựng lại
                  </Button>
                </div>
                <details className="text-sm">
                  <summary className="cursor-pointer text-muted-foreground">Giọng và điểm thử giọng</summary>
                  <ul className="mt-2 flex flex-col gap-1">
                    {shown.data.casting.map((c) => (
                      <li key={c.role}>{c.speaker}: {c.voice_name} · nhịp {c.rate.toFixed(2)} từ mỗi giây</li>
                    ))}
                  </ul>
                </details>
              </Panel>
            ) : null}
          </section>
        ) : null}

        <section aria-labelledby="sitcom-history" className="flex flex-col gap-3 border-t border-border pt-8">
          <h2 id="sitcom-history" className="text-base font-medium">Các tập đã dựng</h2>
          {episodes.isPending ? <Skeleton className="h-16" /> : null}
          {episodes.isError ? <ErrorState title="Không tải được danh sách" onRetry={() => episodes.refetch()} /> : null}
          {episodes.data?.length === 0 ? <p className="text-sm text-muted-foreground">Chưa có tập nào. Tập vừa dựng sẽ hiện ở đây.</p> : null}
          <ul className="flex flex-col divide-y divide-border">
            {(episodes.data ?? []).map((item) => (
              <li key={item.id} className="flex items-center justify-between gap-3 py-2">
                <span className="truncate">{item.topic}</span>
                <Button size="sm" variant="ghost" onClick={() => setViewEpisode(item.id)}>Mở</Button>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </CreateFrame>
  );
}

function CastCell({
  member, value, onChange, characterId, characters, onCharacter,
}: {
  member: CastMember;
  value: string | null;
  onChange: (v: string | null) => void;
  characterId: string | null;
  characters: CharacterItem[];
  onCharacter: (id: string | null) => void;
}) {
  const info = ROLE_INFO[member.role as Role];
  const chosen = characters.find((c) => c.id === characterId) ?? null;
  return (
    <div className="flex min-w-0 flex-1 flex-col gap-1.5 sm:max-w-xs">
      <span className="flex items-center gap-2 text-sm font-medium">
        <span aria-hidden className={`size-2.5 rounded-full ${info.dot}`} />
        {info.name}
      </span>
      <Select
        aria-label={`${characterId ? (characters.find((c) => c.id === characterId)?.name ?? "Không khóa nhân vật") : "Không khóa nhân vật"} · nhân vật cho ${info.name}`}
        value={characterId ?? ""}
        onValueChange={(v) => onCharacter(v === "" ? null : v)}
        options={[{ value: "", label: "Không khóa nhân vật" }, ...characters.map((c) => ({ value: c.id, label: c.name, disabled: !c.voice_id }))]}
        size="sm"
      />
      {chosen ? (
        <span className="text-xs text-muted-foreground">Giọng lấy từ {chosen.name}.</span>
      ) : null}
      <VoicePicker
        label={`${value ? value.replace(/^v3:/, "") : "Tự chọn giọng"} cho ${info.name}`}
        value={value}
        scope={{ engine: "vieneu" }}
        placeholder="Tự chọn giọng"
        onChange={(_id, voice) => onChange(`v3:${voice.name}`)}
      />
    </div>
  );
}

function LineRow(props: {
  index: number;
  total: number;
  line: Line;
  onRole: (r: Role) => void;
  onText: (t: string) => void;
  onCommit: () => void;
  onUp: () => void;
  onDown: () => void;
  onDelete: () => void;
  onInsert: () => void;
}) {
  const { index, total, line } = props;
  const problem = line.text.trim() ? lineProblem(line.text) : null;
  const info = ROLE_INFO[line.role];
  const textId = `line-${line.id}`;
  return (
    <li className="flex flex-col gap-2 p-3 sm:flex-row sm:items-start">
      <div className="flex items-center gap-2 sm:w-36 sm:shrink-0">
        <span className="font-mono text-xs tabular-nums text-muted-foreground">{index + 1}</span>
        <span aria-hidden className={`size-2.5 shrink-0 rounded-full ${info.dot}`} />
        <label htmlFor={`${textId}-role`} className="sr-only">Người nói</label>
        <select id={`${textId}-role`} value={line.role} onChange={(e) => props.onRole(Number(e.target.value) as Role)} className="h-8 rounded-md border border-input-border bg-surface px-2 text-sm">
          {([0, 1, 2] as Role[]).map((r) => (
            <option key={r} value={r}>{ROLE_INFO[r].name}</option>
          ))}
        </select>
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <label htmlFor={textId} className="sr-only">Câu của {info.name}</label>
        <Textarea
          id={textId}
          rows={2}
          autoGrow
          value={line.text}
          invalid={Boolean(problem)}
          onChange={(e) => props.onText(e.target.value)}
          onBlur={props.onCommit}
          aria-describedby={problem ? `${textId}-problem` : undefined}
        />
        {problem ? <span id={`${textId}-problem`} className="text-xs text-danger">{problemText(problem)}</span> : null}
      </div>
      <div className="flex items-center gap-1 sm:shrink-0">
        <Button size="icon" variant="ghost" aria-label="Lên một dòng" disabled={index === 0} onClick={props.onUp}><ArrowUp className="size-4" /></Button>
        <Button size="icon" variant="ghost" aria-label="Xuống một dòng" disabled={index === total - 1} onClick={props.onDown}><ArrowDown className="size-4" /></Button>
        <Button size="icon" variant="ghost" aria-label="Thêm câu sau dòng này" disabled={total >= MAX_LINES} onClick={props.onInsert}><Plus className="size-4" /></Button>
        <Button size="icon" variant="ghost" aria-label="Xóa câu này" onClick={props.onDelete}><Trash2 className="size-4" /></Button>
      </div>
    </li>
  );
}
