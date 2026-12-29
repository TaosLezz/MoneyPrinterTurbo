"use client";
import * as React from "react";
import { PHONE_QUERY } from "./settings-link";

function subscribe(onChange: () => void) {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return () => undefined;
  const mql = window.matchMedia(PHONE_QUERY);
  mql.addEventListener("change", onChange);
  return () => mql.removeEventListener("change", onChange);
}

function read(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
  return window.matchMedia(PHONE_QUERY).matches;
}

/** True on phones. Follows the window size without a resize listener of our own. */
export function usePhone(): boolean {
  return React.useSyncExternalStore(subscribe, read, () => false);
}
