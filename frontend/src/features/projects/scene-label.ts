/**
 * What a scene is called on screen: the first words of its narration (at most 28 characters,
 * with "…" when cut). The scene id is only the fallback for a scene that has no words.
 */
export const SCENE_LABEL_MAX = 28;

export function sceneLabel(scene: { index: number; name?: string | null; text?: string | null }): string {
  const text = (scene.text ?? "").replace(/\s+/g, " ").trim();
  if (!text) return scene.name || String(scene.index);
  if (text.length <= SCENE_LABEL_MAX) return text;
  const words = text.split(" ");
  let out = "";
  for (const word of words) {
    const next = out ? `${out} ${word}` : word;
    if (next.length > SCENE_LABEL_MAX - 1) break;
    out = next;
  }
  if (!out) out = text.slice(0, SCENE_LABEL_MAX - 1);
  return `${out}…`;
}
