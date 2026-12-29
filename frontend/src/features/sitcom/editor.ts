/**
 * Dialogue editor logic for the sitcom. Mirrors `vn.sitcom.validate_pairs` so that a line
 * that the engine would refuse is shown at the exact line while typing.
 */

export type Role = 0 | 1 | 2;
export type Line = { id: string; role: Role; text: string };

export const MIN_LINES = 2;
export const MAX_LINES = 24;
export const MAX_CHARS = 165;
export const MIN_WORDS = 2;
export const MAX_WORDS = 28;

const BANNED = /(?:nên|hãy|phải|khuyên) (?:mua|bán)|(?:mua|bán) (?:hết|ngay)|an toàn nhất|chắc chắn sinh lời/i;

export type LineProblem =
  | "empty"
  | "too_short"
  | "too_long"
  | "too_many_chars"
  | "pipe"
  | "not_printable"
  | "advice";

const PROBLEM_TEXT: Record<LineProblem, string> = {
  empty: "Câu này đang trống.",
  too_short: "Cần ít nhất hai từ.",
  too_long: "Quá 28 từ. Hãy rút gọn.",
  too_many_chars: "Quá 165 ký tự. Hãy rút gọn.",
  pipe: "Không dùng dấu |.",
  not_printable: "Có ký tự không hiển thị được.",
  advice: "Câu này giống lời khuyên đầu tư. Hãy viết lại.",
};

export function lineProblem(text: string): LineProblem | null {
  const trimmed = text.trim();
  if (!trimmed) return "empty";
  const words = trimmed.split(/\s+/).length;
  if (words < MIN_WORDS) return "too_short";
  if (words > MAX_WORDS) return "too_long";
  if (trimmed.length > MAX_CHARS) return "too_many_chars";
  if (trimmed.includes("|")) return "pipe";
  if (/[\p{Cc}\p{Cf}]/u.test(trimmed) && !/^[^\p{Cc}]*$/u.test(trimmed)) return "not_printable";
  if (BANNED.test(trimmed)) return "advice";
  return null;
}

export function problemText(problem: LineProblem): string {
  return PROBLEM_TEXT[problem];
}

export type DialogueProblem = { reason: "too_few" | "too_many" | "line"; index?: number; problem?: LineProblem };

/** The first problem that the engine would refuse, or null when the dialogue can be sent. */
export function dialogueProblem(lines: Line[]): DialogueProblem | null {
  if (lines.length < MIN_LINES) return { reason: "too_few" };
  if (lines.length > MAX_LINES) return { reason: "too_many" };
  for (let index = 0; index < lines.length; index += 1) {
    const problem = lineProblem(lines[index].text);
    if (problem) return { reason: "line", index, problem };
  }
  return null;
}

/** The request body shape `story` expects: [[role, text], ...]. Only call when `dialogueProblem` is null. */
export function toStoryPayload(lines: Line[]): { role: Role; text: string }[] {
  return lines.map((line) => ({ role: line.role, text: line.text.trim() }));
}

let counter = 0;
export function newLineId(): string {
  counter += 1;
  return `line-${Date.now().toString(36)}-${counter}`;
}

export function makeLine(role: Role, text: string): Line {
  return { id: newLineId(), role, text };
}

export function addLine(lines: Line[], role: Role, afterIndex: number | null): Line[] {
  const line = makeLine(role, "");
  if (afterIndex === null || afterIndex < 0) return [...lines, line];
  return [...lines.slice(0, afterIndex + 1), line, ...lines.slice(afterIndex + 1)];
}

export function deleteLine(lines: Line[], index: number): Line[] {
  return lines.filter((_, i) => i !== index);
}

/** Move one line up (-1) or down (+1); out-of-range moves return the same array. */
export function moveLine(lines: Line[], index: number, delta: -1 | 1): Line[] {
  const target = index + delta;
  if (index < 0 || index >= lines.length || target < 0 || target >= lines.length) return lines;
  const next = [...lines];
  [next[index], next[target]] = [next[target], next[index]];
  return next;
}

export function setRole(lines: Line[], index: number, role: Role): Line[] {
  return lines.map((line, i) => (i === index ? { ...line, role } : line));
}

export function setText(lines: Line[], index: number, text: string): Line[] {
  return lines.map((line, i) => (i === index ? { ...line, text } : line));
}

/** Sentence-level example topics for the first moment. */
export const EXAMPLE_TOPICS = ["Tại sao tiền mất giá?", "Vì sao cà phê tăng giá?", "Có nên để dành tiền mặt?"];

/** Roles and what people call them. Each role has one fixed colour token, the same in the cast and the dialogue. */
export const ROLE_INFO: Record<Role, { name: string; short: string; dot: string }> = {
  0: { name: "Bố Bình", short: "Bố", dot: "bg-accent" },
  1: { name: "Mẹ Ly", short: "Mẹ", dot: "bg-warning" },
  2: { name: "Vinh", short: "Con", dot: "bg-success" },
};

const SPEAKER_ROLE: Record<string, Role> = {
  "bố": 0,
  "bố bình": 0,
  "bo": 0,
  "mẹ": 1,
  "mẹ ly": 1,
  "me": 1,
  "vinh": 2,
  "con": 2,
};

/**
 * Reads pasted dialogue, one line per row: "Bố Bình: câu nói", "Mẹ: ...", "Vinh: ...".
 * Rows with an unknown speaker keep the role of the row above (or bố). Blank rows are skipped.
 */
export function parseDialogue(text: string): Line[] {
  const lines: Line[] = [];
  let role: Role = 0;
  for (const raw of text.split(/\r?\n/)) {
    const row = raw.trim();
    if (!row) continue;
    const match = /^([^:]{1,20}):\s*(.*)$/.exec(row);
    if (match) {
      const known = SPEAKER_ROLE[match[1].trim().toLocaleLowerCase("vi-VN")];
      if (known !== undefined) {
        role = known;
        lines.push(makeLine(role, match[2]));
        continue;
      }
    }
    lines.push(makeLine(role, row));
  }
  return lines;
}
