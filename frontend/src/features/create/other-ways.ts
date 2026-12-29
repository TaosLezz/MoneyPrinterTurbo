import { Clapperboard, Film, Images, Layers, MonitorPlay, Sparkles, Users, type LucideIcon } from "lucide-react";

import { CREATE_MODES } from "@/components/layout/nav";

/** Icon per creator. Names and hints come from CREATE_MODES (the one list of creators). */
const ICONS: Record<string, LucideIcon> = {
  "/create/local": Clapperboard,
  "/create/sources": Layers,
  "/create/creative": Film,
  "/create/batch": Images,
  "/create/sitcom": Users,
  "/create/product": MonitorPlay,
  "/create/anime": Sparkles,
};

/** `style` links a row to its readiness in /create/options; `null` = no start path from Home. */
const STYLE_FOR: Record<string, string | null> = {
  "/create/local": "local",
  "/create/sources": "stock",
  "/create/creative": "creative",
  "/create/batch": "creative",
  "/create/sitcom": "sitcom",
  "/create/product": null,
  "/create/anime": null,
};

export const OTHER_WAYS = CREATE_MODES.map((mode) => ({
  href: mode.href,
  label: mode.label,
  en: mode.en,
  line: mode.hint,
  lineEn: mode.hintEn,
  style: STYLE_FOR[mode.href] ?? null,
  icon: ICONS[mode.href] ?? Sparkles,
}));
