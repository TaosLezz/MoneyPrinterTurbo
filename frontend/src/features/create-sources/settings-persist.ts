"use client";

import { mutationErrorText } from "@/features/mutation-error";
import { useCallback, useEffect, useRef, useState } from "react";

import { useSettingSave } from "./api";

/**
 * A catalogue field that writes a setting (`writes: "app.…"`) saves that one key when the person changes it.
 * Choices and switches save at once; text, numbers and sliders wait a moment after the last change.
 * Nothing is saved on mount, and an untouched field is never sent. `onSaved` lets the page run its check again:
 * prices and the admission read the configuration.
 */
export function useSettingPersist(onSaved: () => void) {
  const { mutateAsync } = useSettingSave();
  const [values, setValues] = useState<Record<string, string | number | boolean | null>>({});
  const savedValues = useRef<typeof values>({});
  const [pending, setPending] = useState(0);
  const timers = useRef(new Map<string, number>());
  const [errors, setErrors] = useState<Record<string, string>>({});
  const onSavedRef = useRef(onSaved);
  useEffect(() => {
    onSavedRef.current = onSaved;
  }, [onSaved]);

  const persist = useCallback(
    (path: string, value: string | number | boolean | null, immediate: boolean) => {
      if (!path.startsWith("app.")) return;
      setValues((current) => ({ ...current, [path]: value }));
      if (!timers.current.has(path)) setPending((count) => count + 1);
      const run = async () => {
        timers.current.delete(path);
        try {
          const out = await mutateAsync({ path, value });
          setErrors((current) => ({ ...current, [path]: out.status === "saved" ? "" : "pending" }));
          if (out.status === "saved") {
            savedValues.current[path] = value;
            onSavedRef.current();
          }
        } catch (error) {
          const previous = savedValues.current[path];
          setValues((current) => current[path] === value ? { ...current, [path]: previous } : current);
          setErrors((current) => ({ ...current, [path]: mutationErrorText(error) }));
        } finally {
          setPending((count) => count - 1);
        }
      };
      window.clearTimeout(timers.current.get(path));
      if (immediate) void run();
      else timers.current.set(path, window.setTimeout(run, 600));
    },
    [mutateAsync],
  );

  const errorOf = useCallback((path: string) => errors[path] || undefined, [errors]);
  return { persist, errorOf, values, busy: pending > 0 };
}
