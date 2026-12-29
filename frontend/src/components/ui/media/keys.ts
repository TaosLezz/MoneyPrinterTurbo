/**
 * Pure keyboard mapping for the video player, so it can be tested without a DOM.
 * J / K / L: back 10 s / pause / forward 10 s (K toggles when the caller asks for toggle).
 * ← / →: 5 s, with Shift 1 s. ↑ / ↓: volume. , and . step one frame. M mute, F fullscreen, C captions, 0-9 jump.
 */
export type VideoKeyAction =
  | { type: "toggle" }
  | { type: "seekBy"; seconds: number }
  | { type: "frame"; direction: 1 | -1 }
  | { type: "volumeBy"; delta: number }
  | { type: "mute" }
  | { type: "fullscreen" }
  | { type: "captions" }
  | { type: "seekFraction"; fraction: number }
  | { type: "rateBy"; delta: number };

export function videoKeyAction(key: string, shift = false): VideoKeyAction | null {
  switch (key) {
    case " ":
    case "k":
    case "K":
      return { type: "toggle" };
    case "j":
    case "J":
      return { type: "seekBy", seconds: -10 };
    case "l":
    case "L":
      return { type: "seekBy", seconds: 10 };
    case "ArrowLeft":
      return { type: "seekBy", seconds: shift ? -1 : -5 };
    case "ArrowRight":
      return { type: "seekBy", seconds: shift ? 1 : 5 };
    case "ArrowUp":
      return { type: "volumeBy", delta: 0.05 };
    case "ArrowDown":
      return { type: "volumeBy", delta: -0.05 };
    case ",":
      return { type: "frame", direction: -1 };
    case ".":
      return { type: "frame", direction: 1 };
    case "m":
    case "M":
      return { type: "mute" };
    case "f":
    case "F":
      return { type: "fullscreen" };
    case "c":
    case "C":
      return { type: "captions" };
    case "<":
      return { type: "rateBy", delta: -0.25 };
    case ">":
      return { type: "rateBy", delta: 0.25 };
    default:
      if (/^[0-9]$/.test(key)) return { type: "seekFraction", fraction: Number(key) / 10 };
      return null;
  }
}

/** Keys that must not trigger the player when the focus is in a text field. */
export function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  return target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement;
}
