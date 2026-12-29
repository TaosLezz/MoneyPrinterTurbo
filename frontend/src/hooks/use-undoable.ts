"use client";

import { useCallback, useMemo, useState } from "react";

type History<T> = { past: T[]; present: T; future: T[] };

/**
 * Undo/redo for an editor. `set(next)` records a step; `setTransient(next)` changes
 * the value without a step (for example while a slider is dragged). Pure reducers
 * are exported for tests.
 */
export function pushHistory<T>(state: History<T>, next: T, limit: number): History<T> {
  if (Object.is(next, state.present)) return state;
  const past = [...state.past, state.present].slice(-limit);
  return { past, present: next, future: [] };
}

export function undoHistory<T>(state: History<T>): History<T> {
  if (state.past.length === 0) return state;
  const previous = state.past[state.past.length - 1];
  return { past: state.past.slice(0, -1), present: previous, future: [state.present, ...state.future] };
}

export function redoHistory<T>(state: History<T>): History<T> {
  if (state.future.length === 0) return state;
  const [next, ...rest] = state.future;
  return { past: [...state.past, state.present], present: next, future: rest };
}

export function useUndoable<T>(initial: T, limit = 100) {
  const [state, setState] = useState<History<T>>({ past: [], present: initial, future: [] });

  const set = useCallback(
    (next: T | ((current: T) => T)) =>
      setState((current) => {
        const value = typeof next === "function" ? (next as (c: T) => T)(current.present) : next;
        return pushHistory(current, value, limit);
      }),
    [limit],
  );
  const setTransient = useCallback(
    (next: T) => setState((current) => ({ ...current, present: next })),
    [],
  );
  const undo = useCallback(() => setState((current) => undoHistory(current)), []);
  const redo = useCallback(() => setState((current) => redoHistory(current)), []);

  return useMemo(
    () => ({
      value: state.present,
      set,
      setTransient,
      undo,
      redo,
      canUndo: state.past.length > 0,
      canRedo: state.future.length > 0,
    }),
    [state, set, setTransient, undo, redo],
  );
}
