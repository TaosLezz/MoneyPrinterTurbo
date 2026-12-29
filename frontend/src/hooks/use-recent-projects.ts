"use client";

import { useSyncExternalStore } from "react";

export type RecentProject = { id: string; name: string };

const KEY = "mpt.recentProjects";
const MAX = 5;
const EMPTY: RecentProject[] = [];

/** Recent project names and ids, kept in this browser only. Never stores files or keys. */
export function readRecent(storage: Pick<Storage, "getItem"> | undefined = globalThis.localStorage): RecentProject[] {
  try {
    const raw = storage?.getItem(KEY);
    if (!raw) return EMPTY;
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return EMPTY;
    return parsed
      .filter((item): item is RecentProject =>
        typeof item === "object" && item !== null && typeof (item as RecentProject).id === "string" && typeof (item as RecentProject).name === "string",
      )
      .slice(0, MAX);
  } catch {
    return EMPTY;
  }
}

export function rememberProject(project: RecentProject, storage: Pick<Storage, "getItem" | "setItem"> = globalThis.localStorage) {
  const next = [project, ...readRecent(storage).filter((item) => item.id !== project.id)].slice(0, MAX);
  storage.setItem(KEY, JSON.stringify(next));
  window.dispatchEvent(new Event("mpt:recent-projects"));
}

let cachedRaw: string | null = null;
let cachedValue: RecentProject[] = EMPTY;

function snapshot() {
  const raw = globalThis.localStorage?.getItem(KEY) ?? null;
  if (raw !== cachedRaw) {
    cachedRaw = raw;
    cachedValue = readRecent();
  }
  return cachedValue;
}

function subscribe(onChange: () => void) {
  window.addEventListener("mpt:recent-projects", onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener("mpt:recent-projects", onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function useProjectsRecent(): RecentProject[] {
  return useSyncExternalStore(subscribe, snapshot, () => EMPTY);
}
