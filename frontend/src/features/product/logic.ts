/**
 * Copy rules of the product ad, as the old page had them: a blank field lets AI (or the style) decide;
 * "hide" sends an empty string, which removes that line from the film.
 */
export type CopyField = { text: string; hidden: boolean };

export function copyValue(field: CopyField): string | null {
  if (field.hidden) return "";
  const trimmed = field.text.trim();
  return trimmed ? trimmed : null;
}

export const COPY_LIMITS = { name: 42, detail: 48, slogan: 48 } as const;

export const PHOTO_RULES = {
  accept: [".jpg", ".jpeg", ".png", ".webp", ".avif", ".bmp"],
  maxBytes: 32 * 1024 * 1024,
};

/** Keys of the plain names for choices, palettes, motifs and moves (texts live in messages.ts). */
export const CHOICE_KEYS: Record<string, { title: "choice_director_title" | "choice_auto_title"; note: "choice_director_note" | "choice_auto_note" }> = {
  director: { title: "choice_director_title", note: "choice_director_note" },
  auto: { title: "choice_auto_title", note: "choice_auto_note" },
};
export const PALETTE_KEYS: Record<string, "palette_eclipse" | "palette_ember" | "palette_sand" | "palette_forest" | "palette_orchid"> = {
  eclipse: "palette_eclipse",
  ember: "palette_ember",
  sand: "palette_sand",
  forest: "palette_forest",
  orchid: "palette_orchid",
};
export const MOTIF_KEYS: Record<string, "motif_wave" | "motif_orbit" | "motif_silk" | "motif_sun"> = {
  wave: "motif_wave",
  orbit: "motif_orbit",
  silk: "motif_silk",
  sun: "motif_sun",
};
export const MOVE_KEYS: Record<string, "move_push" | "move_pull" | "move_drift"> = { push: "move_push", pull: "move_pull", drift: "move_drift" };

/** Uploads are kept 48 hours on the server; a draft older than this asks for the photo again. */
export const UPLOAD_TTL_MS = 47 * 60 * 60 * 1000;

export function photoStillKept(uploadedAt: number, now: number): boolean {
  return now - uploadedAt < UPLOAD_TTL_MS;
}

/** The first choice that can run, so the screen never starts on a disabled option. */
export function firstAvailable(keys: { key: string; available: boolean }[], wanted: string): string {
  const current = keys.find((k) => k.key === wanted);
  if (current?.available) return wanted;
  return keys.find((k) => k.available)?.key ?? wanted;
}

/** Frames the film has, and where the progress bar stands; null when nothing is known yet. */
export function framesDone(progress: number | null | undefined, total: number): number | null {
  if (progress == null) return null;
  return Math.min(total, Math.round(progress * total));
}
