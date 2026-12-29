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
  accept: [".jpg", ".jpeg", ".png", ".webp"],
  maxBytes: 20 * 1024 * 1024,
};

/** Uploads are kept 48 hours on the server; a draft older than this asks for the photo again. */
export const UPLOAD_TTL_MS = 47 * 60 * 60 * 1000;

export function photoStillKept(uploadedAt: number, now: number): boolean {
  return now - uploadedAt < UPLOAD_TTL_MS;
}

/** The direction's palette and motif names, as people read them (from the old page). */
export const PALETTE_NAMES: Record<string, string> = {
  eclipse: "Xanh đêm",
  ember: "Đỏ ánh vàng",
  sand: "Hổ phách",
  forest: "Ngọc bích",
  orchid: "Tím lan",
};
export const MOTIF_NAMES: Record<string, string> = { wave: "Sóng âm", orbit: "Quỹ đạo", silk: "Dải lụa", sun: "Nắng xiên" };
export const MOVE_NAMES: Record<string, string> = { push: "Tiến gần", pull: "Lùi xa", drift: "Lướt ngang" };

/** Frames the film has, and where the progress bar stands; null when nothing is known yet. */
export function framesDone(progress: number | null | undefined, total: number): number | null {
  if (progress == null) return null;
  return Math.min(total, Math.round(progress * total));
}
