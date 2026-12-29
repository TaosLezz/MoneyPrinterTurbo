"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { clearDraft, readDraft, writeDraft, type DraftStorage } from "@/lib/drafts";
import { useDebouncedValue } from "./use-debounced-value";

export type LocalDraft<T> = {
  /** The value to edit: the recovered draft, or `initial`. */
  value: T;
  set: (next: T | ((current: T) => T)) => void;
  /** Set when a draft was recovered on load; show "Đã khôi phục bản nháp" with a discard action. */
  recovered: { savedAt: number } | null;
  discard: () => void;
  /** True when the latest edit has been written (the debounce has settled). */
  saved: boolean;
  /** True once the stored draft (if any) has been read: effects that depend on `value` wait for it. */
  loaded: boolean;
};

/**
 * Typed, versioned, debounced draft of an editor's state. Pass `validate` so a
 * draft from an older shape is ignored instead of breaking the screen.
 * Secret-looking fields are refused (see lib/drafts.ts).
 */
export function useLocalDraft<T>(options: {
  key: string;
  version: number;
  initial: T;
  validate: (value: unknown) => value is T;
  delay?: number;
  storage?: DraftStorage;
}): LocalDraft<T> {
  const { key, version, initial, validate, delay = 800, storage } = options;
  const [recovered, setRecovered] = useState<{ savedAt: number } | null>(null);
  const [value, setValue] = useState<T>(initial);
  const [loaded, setLoaded] = useState(false);
  const loadedOnce = useRef(false);
  const target = useCallback(() => storage ?? (typeof window === "undefined" ? undefined : window.localStorage), [storage]);

  // Load once, after mount (so the server HTML matches).
  useEffect(() => {
    if (loadedOnce.current) return;
    loadedOnce.current = true;
    const store = target();
    if (!store) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- storage read is external state
      setLoaded(true);
      return;
    }
    const draft = readDraft(store, key, version, validate);
    setLoaded(true);
    if (draft) {
      // Reading storage is external state; it must happen after mount to keep SSR HTML equal.
      setValue(draft.data);
      setRecovered({ savedAt: draft.savedAt });
    }
    // validate is a stable guard passed by the caller; key/version define the storage slot.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, version]);

  const debounced = useDebouncedValue(value, delay);
  const dirty = useRef(false);
  useEffect(() => {
    if (!dirty.current) return;
    const store = target();
    if (!store) return;
    try {
      writeDraft(store, key, version, debounced);
    } catch {
      // A value that cannot be stored (for example a secret field) is not written.
    }
  }, [debounced, key, version, target]);

  // The last edit must survive a reload or a page change inside the debounce window.
  const latest = useRef({ value, saved: true });
  useEffect(() => {
    latest.current = { value, saved: value === debounced };
  }, [value, debounced]);
  useEffect(() => {
    const flush = () => {
      const store = target();
      if (!store || !dirty.current || latest.current.saved) return;
      try {
        writeDraft(store, key, version, latest.current.value);
      } catch {
        // As above: a value that cannot be stored is not written.
      }
    };
    window.addEventListener("pagehide", flush);
    return () => {
      window.removeEventListener("pagehide", flush);
      flush();
    };
  }, [key, version, target]);

  const set = useCallback((next: T | ((current: T) => T)) => {
    dirty.current = true;
    setValue((current) => (typeof next === "function" ? (next as (c: T) => T)(current) : next));
  }, []);

  const discard = useCallback(() => {
    const store = target();
    if (store) clearDraft(store, key);
    setRecovered(null);
    dirty.current = false;
    setValue(initial);
    // `initial` is read at discard time; callers pass a constant.
  }, [initial, key, target]);

  return { value, set, recovered, discard, saved: value === debounced, loaded };
}
