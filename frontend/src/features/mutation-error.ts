import { asApiError } from "@/lib/api/errors";
import { localizeText } from "@/lib/messages";
import { usePreferences } from "@/stores/preferences";

export function mutationErrorText(error: unknown): string {
  const { message, hint } = asApiError(error);
  const { locale } = usePreferences.getState();
  return [message, hint].filter(Boolean).map((text) => localizeText(text, locale)).join(" ");
}
