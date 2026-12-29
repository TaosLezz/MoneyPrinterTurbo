"use client";

import * as React from "react";
import { claimPlayback, getActivePlayback, registerPlayer, releasePlayback, subscribePlayback } from "./playback";

/**
 * Registers a media element with the playback controller. Wire `onPlaying` / `onStopped` to the
 * element's play and pause events. `pause` is called when another sound starts.
 */
export function usePlaybackRegistration(pause: () => void, group: string | null = null) {
  const pauseRef = React.useRef(pause);
  const idRef = React.useRef<symbol | null>(null);

  React.useEffect(() => {
    pauseRef.current = pause;
  });

  React.useEffect(() => {
    const registration = registerPlayer({ pause: () => pauseRef.current() }, group);
    idRef.current = registration.id;
    return () => {
      idRef.current = null;
      registration.unregister();
    };
  }, [group]);

  return {
    onPlaying: () => {
      if (idRef.current) claimPlayback(idRef.current);
    },
    onStopped: () => {
      if (idRef.current) releasePlayback(idRef.current);
    },
  };
}

/** True when the given player id is the active one. Re-renders only when that changes. */
export function useIsPlaybackActive(id: symbol | null): boolean {
  return React.useSyncExternalStore(
    subscribePlayback,
    () => id !== null && getActivePlayback() === id,
    () => false,
  );
}
