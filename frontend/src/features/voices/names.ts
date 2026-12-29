import type { VoiceOut } from "./api";
import { translate, type Locale } from "@/i18n";
import { messages } from "./messages";

const LOCALE_PREFIX = /^[a-z]{2,3}-[A-Z]{2}-/;

/** Human name: "af-ZA-AdriNeural" → "Adri". Names that are already plain stay as they are. */
export function displayName(v: Pick<VoiceOut, "name">): string {
  return v.name.replace(LOCALE_PREFIX, "").replace(/Neural$/, "").trim() || v.name;
}

/** Language name from the code, Vietnamese by default: "en-US" → "Tiếng Anh (Hoa Kỳ)". Unknown codes stay readable. */
export function languageName(code: string | null | undefined, locale: Locale = "vi"): string {
  if (!code) return translate(messages, locale)("langUnknown");
  try {
    const dn = new Intl.DisplayNames([locale === "vi" ? "vi" : "en"], { type: "language" });
    const text = dn.of(code);
    if (!text || text === code) return code;
    const cap = text.charAt(0).toUpperCase() + text.slice(1);
    return cap;
  } catch {
    return code;
  }
}

const GENDER: Record<string, keyof typeof messages.vi> = { female: "female", male: "male", neutral: "neutral", Female: "female", Male: "male", "Nữ": "female", "Nam": "male" };

/** Short line under the name: language, gender, style. Only what the provider states. */
export function shortLine(v: VoiceOut, locale: Locale = "vi"): string {
  const t = translate(messages, locale);
  const parts = [
    v.language ? languageName(v.language, locale) : null,
    v.gender ? (GENDER[v.gender] ? t(GENDER[v.gender]) : v.gender) : null,
    ...(v.style ?? []),
  ].filter((x): x is string => Boolean(x));
  return parts.join(" · ");
}

/** The four kinds shown with their own label, never mixed up. */
export function voiceKind(v: VoiceOut, locale: Locale = "vi"): { key: "service" | "reference" | "profile" | "local"; label: string } {
  const t = translate(messages, locale);
  if (v.source === "api") return { key: "service", label: t("kindService") };
  if (v.id.includes("ref-")) return { key: "reference", label: t("kindReference") };
  if (v.kind === "profile") return { key: "profile", label: t("kindProfile") };
  return { key: "local", label: t("kindLocal") };
}

/** Default test sentence, in the voice's language, when the person has not typed one. */
export function defaultSentence(lang: string | null | undefined): string {
  if (!lang || lang.startsWith("vi")) return "Xin chào, đây là giọng đọc thử để bạn nghe trước khi chọn.";
  if (lang.startsWith("en")) return "Hello, this is a short test so you can hear this voice before you choose it.";
  return "Xin chào, đây là giọng đọc thử để bạn nghe trước khi chọn.";
}
