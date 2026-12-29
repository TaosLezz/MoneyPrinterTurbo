"use client";
import * as React from "react";
import { Button, InlineAlert } from "@/components/ui";
import { ApiError } from "@/lib/api/errors";
import { useProviders, type VoiceOut } from "./api";

/**
 * Consent for cloud voices. A voice from a service outside this machine (source "api") sends the
 * sentence out, and the service may charge. The person confirms once per provider for this session.
 * The confirmation lives in memory only: never in storage, never in the URL. The server refuses
 * without the flag too (402 consent_required), so this screen cannot skip it.
 */

let version = 0;
const confirmed = new Set<string>();
const listeners = new Set<() => void>();

export function isConfirmed(provider: string): boolean {
  return confirmed.has(provider);
}

export function confirmProvider(provider: string): void {
  if (confirmed.has(provider)) return;
  confirmed.add(provider);
  version += 1;
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Changes whenever a provider is confirmed; components re-read isConfirmed() on render. */
export function useConsentVersion(): number {
  return React.useSyncExternalStore(subscribe, () => version, () => version);
}

export function isConsentError(error: unknown): boolean {
  return error instanceof ApiError && error.code === "consent_required";
}

/** Plain Vietnamese name of a provider, from the provider list when it is loaded. */
export function useProviderLabel(): (id: string) => string {
  const providers = useProviders();
  const rows = providers.data;
  return React.useCallback((id: string) => rows?.find((p) => p.provider === id)?.label ?? id, [rows]);
}

export type ConsentRequest = {
  /** Provider ids the person still has to confirm. */
  providers: string[];
  /** The sentence that would be sent. */
  text: string;
  /** What the confirm button does, e.g. "nghe thử" or "so sánh". */
  action: string;
  onConfirm: () => void;
  onCancel: () => void;
};

/**
 * Guard for every action that may send text to a cloud service (preview, compare, picker preview).
 * `guard` runs `run(consent)` at once when nothing needs asking, or stores a request that the
 * ConsentPrompt shows inline. `ask` always asks, e.g. after the server answered 402.
 */
export function useConsentGate() {
  const [request, setRequest] = React.useState<ConsentRequest | null>(null);

  const ask = React.useCallback(
    (voices: VoiceOut[], text: string, action: string, run: (consent: boolean) => void, onDenied?: () => void) => {
      const providers = [...new Set(voices.filter((v) => v.source === "api").map((v) => v.provider))];
      setRequest({
        providers,
        text,
        action,
        onConfirm: () => {
          providers.forEach(confirmProvider);
          setRequest(null);
          run(true);
        },
        onCancel: () => {
          setRequest(null);
          onDenied?.();
        },
      });
    },
    [],
  );

  const guard = React.useCallback(
    (voices: VoiceOut[], text: string, action: string, run: (consent: boolean) => void, onDenied?: () => void) => {
      const cloud = voices.filter((v) => v.source === "api");
      if (cloud.length === 0) {
        run(false);
        return;
      }
      if (cloud.every((v) => isConfirmed(v.provider))) {
        run(true);
        return;
      }
      ask(voices, text, action, run, onDenied);
    },
    [ask],
  );

  const cancel = React.useCallback(() => request?.onCancel(), [request]);
  const confirm = React.useCallback(() => request?.onConfirm(), [request]);
  return { request, guard, ask, confirm, cancel, clear: () => setRequest(null) };
}

/** Inline prompt: what is sent, to whom, and that it may cost money. Shown where the action started. */
export function ConsentPrompt({ request, onConfirm, onCancel }: { request: ConsentRequest; onConfirm: () => void; onCancel: () => void }) {
  const labelOf = useProviderLabel();
  const names = request.providers.map(labelOf).join(", ") || "dịch vụ bên ngoài";
  return (
    <InlineAlert tone="warning" title={`Gửi câu này tới ${names}?`}>
      <div className="flex flex-col gap-2">
        <p>
          Câu “{request.text}” sẽ được gửi tới {names}, ra khỏi máy này. Dịch vụ có thể tính phí cho mỗi lần tạo.
          Bạn chỉ cần đồng ý một lần cho mỗi dịch vụ trong phiên làm việc này.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="primary" onClick={onConfirm}>Đồng ý và {request.action}</Button>
          <Button size="sm" variant="ghost" onClick={onCancel}>Hủy</Button>
        </div>
      </div>
    </InlineAlert>
  );
}
