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
export const PHOTO_HINT = "JPG, PNG, WebP, AVIF hoặc BMP, tối đa 32 MB. Nên chọn ảnh rõ nét, có một sản phẩm chính.";

/** Plain names for the style choices. The technical name goes in the description, never the title. */
export const CHOICE_TITLES: Record<string, string> = { director: "Dựng riêng theo ảnh", auto: "Tự động" };
export const CHOICE_NOTES: Record<string, string> = {
  director: "AI Art Director · phân tích ảnh trên máy",
  auto: "Chọn một mẫu theo loại sản phẩm",
};

/** The first choice that can run, so the screen never starts on a disabled option. */
export function firstAvailable(keys: { key: string; available: boolean }[], wanted: string): string {
  const current = keys.find((k) => k.key === wanted);
  if (current?.available) return wanted;
  return keys.find((k) => k.available)?.key ?? wanted;
}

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
