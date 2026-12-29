/**
 * Provider rows link to the settings page. The server still names the old "tts" section; the
 * settings list (settings/types.ts) calls it "voice". Anything else is passed through unchanged.
 */
export function settingsHref(link: string | null | undefined): string | null {
  if (!link) return null;
  return link.replace(/^\/settings\/tts(?=[/?#]|$)/, "/settings/voice");
}

/** Phones (under 640 px): the picker opens as a sheet instead of a popover. */
export const PHONE_QUERY = "(max-width: 639px)";
