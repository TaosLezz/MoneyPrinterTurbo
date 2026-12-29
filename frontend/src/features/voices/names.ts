import type { VoiceOut } from "./api";

const LOCALE_PREFIX = /^[a-z]{2,3}-[A-Z]{2}-/;

/** Human name: "af-ZA-AdriNeural" → "Adri". Names that are already plain stay as they are. */
export function displayName(v: Pick<VoiceOut, "name">): string {
  return v.name.replace(LOCALE_PREFIX, "").replace(/Neural$/, "").trim() || v.name;
}

/** Language in Vietnamese, from the code: "en-US" → "Tiếng Anh (Hoa Kỳ)". Unknown codes stay readable. */
export function languageName(code: string | null | undefined): string {
  if (!code) return "Chưa rõ ngôn ngữ";
  try {
    const dn = new Intl.DisplayNames(["vi"], { type: "language" });
    const text = dn.of(code);
    if (!text || text === code) return code;
    const cap = text.charAt(0).toUpperCase() + text.slice(1);
    return cap.replace(/^Tiếng (\S)/, (m) => m);
  } catch {
    return code;
  }
}

const GENDER: Record<string, string> = { female: "Nữ", male: "Nam", neutral: "Trung tính", Female: "Nữ", Male: "Nam", Nữ: "Nữ", Nam: "Nam" };

/** Short line under the name: language, gender, style. Only what the provider states. */
export function shortLine(v: VoiceOut): string {
  const parts = [
    v.language ? languageName(v.language) : null,
    v.gender ? GENDER[v.gender] ?? v.gender : null,
    ...(v.style ?? []),
  ].filter((x): x is string => Boolean(x));
  return parts.join(" · ");
}

/** The four kinds shown with their own label, never mixed up. */
export function voiceKind(v: VoiceOut): { key: "service" | "reference" | "profile" | "local"; label: string } {
  if (v.source === "api") return { key: "service", label: "Giọng của dịch vụ" };
  if (v.id.includes("ref-")) return { key: "reference", label: "Mẫu tham chiếu" };
  if (v.kind === "profile") return { key: "profile", label: "Hồ sơ giọng" };
  return { key: "local", label: "File gốc (giọng có sẵn trên máy)" };
}

/** Default test sentence, in the voice's language, when the person has not typed one. */
export function defaultSentence(lang: string | null | undefined): string {
  if (!lang || lang.startsWith("vi")) return "Xin chào, đây là giọng đọc thử để bạn nghe trước khi chọn.";
  if (lang.startsWith("en")) return "Hello, this is a short test so you can hear this voice before you choose it.";
  return "Xin chào, đây là giọng đọc thử để bạn nghe trước khi chọn.";
}
