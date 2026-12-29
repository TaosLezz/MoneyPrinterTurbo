"use client";

import { useSyncExternalStore } from "react";

const noop = () => () => {};

/** False during server rendering and the first client render, true after hydration. */
export function useHasMounted(): boolean {
  return useSyncExternalStore(
    noop,
    () => true,
    () => false,
  );
}
