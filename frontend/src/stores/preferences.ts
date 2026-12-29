"use client";

import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

import type { Locale } from "@/i18n";

/** Choices about the screen, kept in this browser. Never put keys or tokens here. */
type Preferences = {
  locale: Locale;
  sidebarCollapsed: boolean;
  /** The short guide on the home page was closed. */
  guideClosed: boolean;
  setLocale: (locale: Locale) => void;
  setSidebarCollapsed: (collapsed: boolean) => void;
  setGuideClosed: (closed: boolean) => void;
};

export const usePreferences = create<Preferences>()(
  persist(
    (set) => ({
      locale: "vi",
      sidebarCollapsed: false,
      guideClosed: false,
      setLocale: (locale) => set({ locale }),
      setSidebarCollapsed: (sidebarCollapsed) => set({ sidebarCollapsed }),
      setGuideClosed: (guideClosed) => set({ guideClosed }),
    }),
    {
      name: "mpt.preferences",
      version: 1,
      storage: createJSONStorage(() => localStorage),
      // The server renders the defaults; <Providers> loads the saved ones after hydration.
      skipHydration: true,
    },
  ),
);
