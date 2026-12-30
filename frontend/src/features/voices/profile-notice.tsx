import { useT } from "@/i18n";
import type { VoiceOut } from "./api";
import { messages } from "./messages";

export function ProfileNotice({ voice }: { voice?: VoiceOut }) {
  const t = useT(messages);
  if (voice?.kind !== "profile") return null;
  return (
    <span role="status" className="block text-xs text-muted-foreground">
      {t("profileRights")}
      <span className="block text-warning">{voice.id.startsWith("f5:") ? t("f5Terms") : voice.licence}</span>
    </span>
  );
}
