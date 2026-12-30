import * as React from "react";
import { DEFAULT_INPUT, DRAFT_KEY, DRAFT_VERSION, isCreateInput } from "@/features/create/state";
import * as sources from "@/features/create-sources/state";
import { readDraft, writeDraft } from "@/lib/drafts";

/**
 * "Dùng trong video mới": the voice goes into the drafts the create screens open with (home and the
 * step-by-step page), so it is really there on the next video, also after a restart.
 */
export function useNewVideoVoice(): [string | null, (voiceId: string) => void] {
  const [voice, setVoice] = React.useState<string | null>(null);
  React.useEffect(() => {
    // Browser storage is external state: read after mount, so the server HTML stays equal.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setVoice(readDraft(window.localStorage, DRAFT_KEY, DRAFT_VERSION, isCreateInput)?.data.voice ?? null);
  }, []);
  const choose = React.useCallback((voiceId: string) => {
    const store = window.localStorage;
    const home = readDraft(store, DRAFT_KEY, DRAFT_VERSION, isCreateInput)?.data ?? DEFAULT_INPUT;
    writeDraft(store, DRAFT_KEY, DRAFT_VERSION, { ...home, voice: voiceId });
    const steps = readDraft(store, sources.DRAFT_KEY, sources.DRAFT_VERSION, sources.isParams)?.data ?? sources.DEFAULT_PARAMS;
    writeDraft(store, sources.DRAFT_KEY, sources.DRAFT_VERSION, { ...steps, voice_mode: "tts", voice_name: voiceId, custom_audio_file: null });
    setVoice(voiceId);
  }, []);
  return [voice, choose];
}
