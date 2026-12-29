/**
 * The script as the editor sees it, and every change to it as a pure function. The undo
 * history is kept by the caller (useUndoable), so each function here returns a new document.
 */
export type Engine = "local" | "classic" | "sitcom" | "creative";

export type Line = {
  id: string;
  speaker: string | null;
  text: string;
  voice: string | null;
  note: string | null;
  seconds: number | null;
};

export type Doc = {
  title: string;
  topic: string;
  target_engine: Engine;
  lines: Line[];
};

/** Reading speed behind every "ước tính" figure. Same as the server (script_store.WORDS_PER_SECOND). */
export const WORDS_PER_SECOND = 4;
export const MAX_LINES = 400;

export const EMPTY_DOC: Doc = { title: "", topic: "", target_engine: "local", lines: [] };

/** What each engine can use. Only these fields are shown in the properties pane. */
export const ENGINE_FIELDS: Record<Engine, { speaker: boolean; voice: boolean; note: boolean; seconds: boolean }> = {
  local: { speaker: false, voice: false, note: false, seconds: true },
  classic: { speaker: false, voice: false, note: true, seconds: false },
  sitcom: { speaker: true, voice: true, note: false, seconds: false },
  creative: { speaker: false, voice: false, note: true, seconds: true },
};

let counter = 0;
/** A line id that is unique in this session. The server keeps ids it is given. */
export function newLineId(): string {
  counter += 1;
  return `l${Date.now().toString(36)}${counter.toString(36)}${Math.random().toString(36).slice(2, 6)}`;
}

export function newLine(text = ""): Line {
  return { id: newLineId(), speaker: null, text, voice: null, note: null, seconds: null };
}

export function wordCount(text: string): number {
  const trimmed = text.trim();
  return trimmed === "" ? 0 : trimmed.split(/\s+/).length;
}

/** Estimated seconds of one line: the time the person set, else the reading estimate. */
export function lineSeconds(line: Line): number {
  if (line.seconds !== null) return line.seconds;
  return Math.round((wordCount(line.text) / WORDS_PER_SECOND) * 10) / 10;
}

export function docStats(doc: Doc): { words: number; lines: number; readingSeconds: number } {
  const words = doc.lines.reduce((sum, line) => sum + wordCount(line.text), 0);
  return { words, lines: doc.lines.length, readingSeconds: Math.round((words / WORDS_PER_SECOND) * 10) / 10 };
}

function clampIndex(index: number, length: number): number {
  return Math.min(Math.max(index, 0), Math.max(length - 1, 0));
}

export function insertAfter(doc: Doc, index: number, text = ""): Doc {
  if (doc.lines.length >= MAX_LINES) return doc;
  const at = index < 0 ? 0 : Math.min(index + 1, doc.lines.length);
  const lines = [...doc.lines.slice(0, at), newLine(text), ...doc.lines.slice(at)];
  return { ...doc, lines };
}

/** Splits a scene at a character offset. Both halves are trimmed; an empty half is not created. */
export function splitAt(doc: Doc, index: number, offset: number): Doc {
  const line = doc.lines[index];
  if (!line || doc.lines.length >= MAX_LINES) return doc;
  const cut = Math.min(Math.max(offset, 0), line.text.length);
  const before = line.text.slice(0, cut).trim();
  const after = line.text.slice(cut).trim();
  if (before === "" || after === "") return doc;
  const first: Line = { ...line, text: before, seconds: null };
  const second: Line = { ...newLine(after), speaker: line.speaker, voice: line.voice, note: line.note };
  return { ...doc, lines: [...doc.lines.slice(0, index), first, second, ...doc.lines.slice(index + 1)] };
}

/** Joins a scene with the one after it. The first line keeps its id and properties. */
export function mergeWithNext(doc: Doc, index: number): Doc {
  const current = doc.lines[index];
  const next = doc.lines[index + 1];
  if (!current || !next) return doc;
  const text = [current.text.trim(), next.text.trim()].filter((part) => part !== "").join(" ");
  const merged: Line = { ...current, text, seconds: null };
  return { ...doc, lines: [...doc.lines.slice(0, index), merged, ...doc.lines.slice(index + 2)] };
}

export function removeAt(doc: Doc, index: number): Doc {
  if (!doc.lines[index]) return doc;
  return { ...doc, lines: doc.lines.filter((_, i) => i !== index) };
}

export function moveLine(doc: Doc, from: number, to: number): Doc {
  if (!doc.lines[from]) return doc;
  const target = clampIndex(to, doc.lines.length);
  if (target === from) return doc;
  const lines = [...doc.lines];
  const [moved] = lines.splice(from, 1);
  lines.splice(target, 0, moved);
  return { ...doc, lines };
}

export function patchLine(doc: Doc, index: number, patch: Partial<Line>): Doc {
  const line = doc.lines[index];
  if (!line) return doc;
  return { ...doc, lines: doc.lines.map((item, i) => (i === index ? { ...line, ...patch } : item)) };
}

/** Replaces all scenes with the given text, one scene per non-empty line. */
export function replaceWithText(doc: Doc, text: string): Doc {
  const lines = text
    .split(/\r?\n/)
    .map((raw) => raw.trim().split(/\s+/).join(" "))
    .filter((raw) => raw !== "")
    .slice(0, MAX_LINES)
    .map((raw) => newLine(raw));
  return { ...doc, lines };
}

/** Plain text for export and for the "Dùng kịch bản" hand-over: speaker prefix only when set. */
export function toPlainText(doc: Doc): string {
  return doc.lines.map((line) => (line.speaker ? `${line.speaker}: ${line.text}` : line.text)).join("\n");
}

/** Same content, ignoring ids: used to tell whether a save or a reload changed anything. */
export function sameContent(a: Doc, b: Doc): boolean {
  const strip = (doc: Doc) =>
    JSON.stringify({
      title: doc.title,
      topic: doc.topic,
      target_engine: doc.target_engine,
      lines: doc.lines.map((line) => ({ speaker: line.speaker, text: line.text, voice: line.voice, note: line.note, seconds: line.seconds })),
    });
  return strip(a) === strip(b);
}
