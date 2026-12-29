/**
 * Typed, versioned drafts for editors, kept in this browser's localStorage.
 * A draft is never a secret: keys named like secrets are refused on save and
 * stripped on load, so a token cannot land in storage by accident.
 */
export const SECRET_KEY_PATTERN = /(api[_-]?key|apikey|token|secret|password|passwd|authorization|cookie|credential|private[_-]?key)/i;

export type DraftEnvelope<T> = { v: number; savedAt: number; data: T };

export class SecretFieldError extends Error {
  constructor(readonly path: string) {
    super(`Field "${path}" looks like a secret and cannot be saved in a draft.`);
    this.name = "SecretFieldError";
  }
}

/** Throws SecretFieldError if any key looks like a secret. Pure. */
export function assertNoSecrets(value: unknown, path = ""): void {
  if (value === null || typeof value !== "object") return;
  for (const [key, inner] of Object.entries(value as Record<string, unknown>)) {
    const here = path ? `${path}.${key}` : key;
    if (SECRET_KEY_PATTERN.test(key)) throw new SecretFieldError(here);
    assertNoSecrets(inner, here);
  }
}

/** Removes secret-looking keys (recursively) from loaded data. Pure. */
export function stripSecrets<T>(value: T): T {
  if (Array.isArray(value)) return value.map((item) => stripSecrets(item)) as T;
  if (value === null || typeof value !== "object") return value;
  const out: Record<string, unknown> = {};
  for (const [key, inner] of Object.entries(value as Record<string, unknown>)) {
    if (SECRET_KEY_PATTERN.test(key)) continue;
    out[key] = stripSecrets(inner);
  }
  return out as T;
}

export type DraftStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

/** Reads a draft. Returns null when missing, unreadable, or from another version. */
export function readDraft<T>(
  storage: DraftStorage,
  key: string,
  version: number,
  validate: (value: unknown) => value is T,
): { data: T; savedAt: number } | null {
  let raw: string | null;
  try {
    raw = storage.getItem(key);
  } catch {
    return null;
  }
  if (!raw) return null;
  try {
    const envelope = JSON.parse(raw) as Partial<DraftEnvelope<unknown>>;
    if (envelope.v !== version || typeof envelope.savedAt !== "number") return null;
    const data = stripSecrets(envelope.data);
    return validate(data) ? { data, savedAt: envelope.savedAt } : null;
  } catch {
    return null;
  }
}

export function writeDraft<T>(storage: DraftStorage, key: string, version: number, data: T, now = Date.now()) {
  assertNoSecrets(data);
  const envelope: DraftEnvelope<T> = { v: version, savedAt: now, data };
  storage.setItem(key, JSON.stringify(envelope));
}

export function clearDraft(storage: DraftStorage, key: string) {
  storage.removeItem(key);
}
