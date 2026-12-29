"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Follow a server-sent event stream while the component is mounted.
 * The browser reconnects by itself; `connected` lets the caller fall back to
 * polling (React Query's `refetchInterval`) while the stream is down.
 */
export function useEventStream<T>(
  url: string | null,
  onEvent: (type: string, data: T) => void,
  types: readonly string[] = ["message"],
) {
  const [connected, setConnected] = useState(false);
  const handler = useRef(onEvent);
  useEffect(() => {
    handler.current = onEvent;
  });
  const names = types.join(",");

  useEffect(() => {
    if (!url) return;
    const source = new EventSource(url);
    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);
    const listen = (event: MessageEvent<string>) => {
      try {
        handler.current(event.type, JSON.parse(event.data) as T);
      } catch {
        // A line that is not JSON (a keep-alive) carries nothing to show.
      }
    };
    for (const name of names.split(",")) source.addEventListener(name, listen);
    return () => {
      source.close();
      setConnected(false);
    };
  }, [url, names]);

  return connected;
}
