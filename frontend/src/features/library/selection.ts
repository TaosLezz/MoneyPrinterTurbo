/**
 * Selection in an ordered list (what is on screen, in order). Click, Shift and Ctrl or Cmd
 * work like a file manager: plain click selects one, Ctrl/Cmd toggles, Shift selects the range
 * from the anchor. Pure, so the rules can be tested without the DOM.
 */

export interface Selection {
  ids: string[];
  anchor: string | null;
  focus: string | null;
}

export const EMPTY_SELECTION: Selection = { ids: [], anchor: null, focus: null };

export type Modifiers = { shift?: boolean; additive?: boolean };

export function isSelected(s: Selection, id: string): boolean {
  return s.ids.includes(id);
}

function rangeIds(ordered: readonly string[], from: string, to: string): string[] {
  const a = ordered.indexOf(from);
  const b = ordered.indexOf(to);
  if (a < 0 || b < 0) return [to];
  const [lo, hi] = a <= b ? [a, b] : [b, a];
  return ordered.slice(lo, hi + 1);
}

/** Click on a row with optional modifiers. */
export function clickSelect(s: Selection, ordered: readonly string[], id: string, mods: Modifiers = {}): Selection {
  if (mods.shift && s.anchor !== null) {
    return { ids: rangeIds(ordered, s.anchor, id), anchor: s.anchor, focus: id };
  }
  if (mods.additive) {
    const has = s.ids.includes(id);
    const ids = has ? s.ids.filter((x) => x !== id) : [...s.ids, id];
    return { ids, anchor: id, focus: id };
  }
  return { ids: [id], anchor: id, focus: id };
}

/** Arrow keys: move the focus; Shift extends the range from the anchor; otherwise one item. */
export function moveFocus(s: Selection, ordered: readonly string[], delta: number, extend = false, columns = 1): Selection {
  if (ordered.length === 0) return EMPTY_SELECTION;
  const current = s.focus === null ? -1 : ordered.indexOf(s.focus);
  const start = current < 0 ? 0 : current;
  const next = Math.min(ordered.length - 1, Math.max(0, start + delta * columns));
  const id = ordered[next];
  if (extend && s.anchor !== null) {
    return { ids: rangeIds(ordered, s.anchor, id), anchor: s.anchor, focus: id };
  }
  return { ids: [id], anchor: id, focus: id };
}

/** Space: toggle the focused item without changing the others. */
export function toggleFocus(s: Selection): Selection {
  if (s.focus === null) return s;
  return clickSelect(s, [s.focus], s.focus, { additive: true });
}

export function selectAll(ordered: readonly string[]): Selection {
  return {
    ids: [...ordered],
    anchor: ordered[0] ?? null,
    focus: ordered[ordered.length - 1] ?? null,
  };
}

/** Keeps only the ids that are still on screen (after a filter change or a reload). */
export function retainVisible(s: Selection, ordered: readonly string[]): Selection {
  const visible = new Set(ordered);
  const ids = s.ids.filter((id) => visible.has(id));
  return {
    ids,
    anchor: s.anchor && visible.has(s.anchor) ? s.anchor : null,
    focus: s.focus && visible.has(s.focus) ? s.focus : null,
  };
}

/** Compare needs two to four items. */
export const COMPARE_MIN = 2;
export const COMPARE_MAX = 4;
export function canCompare(s: Selection): boolean {
  return s.ids.length >= COMPARE_MIN && s.ids.length <= COMPARE_MAX;
}
