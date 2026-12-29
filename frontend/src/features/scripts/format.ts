import { translate, type Locale } from "@/i18n";
import { messages } from "./messages";

/** "0.3 giây" below a minute, "1:05" above. */
export function formatSeconds(value: number, locale: Locale = "vi"): string {
  if (value < 60) return translate(messages, locale)("secondsValue", { count: value.toFixed(value % 1 === 0 ? 0 : 1) });
  const minutes = Math.floor(value / 60);
  const rest = Math.round(value % 60);
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}
