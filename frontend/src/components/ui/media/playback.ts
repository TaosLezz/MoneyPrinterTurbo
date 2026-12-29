/**
 * One sound at a time across the app. Audio elements and unmuted video register here.
 * When one starts, every other registered element that is not in the same `group` pauses.
 * Groups are opt-out: players in one group (e.g. a synchronised comparison) play together.
 */
export interface PlaybackPlayer {
  pause: () => void;
}

interface Entry {
  player: PlaybackPlayer;
  group: string | null;
}

const entries = new Map<symbol, Entry>();
let activeId: symbol | null = null;
const listeners = new Set<() => void>();

function emit() {
  for (const listener of listeners) listener();
}

/** Register a player. Returns the id to use in `claimPlayback`, and an unregister function. */
export function registerPlayer(player: PlaybackPlayer, group: string | null = null): { id: symbol; unregister: () => void } {
  const id = Symbol("player");
  entries.set(id, { player, group });
  return {
    id,
    unregister: () => {
      entries.delete(id);
      if (activeId === id) {
        activeId = null;
        emit();
      }
    },
  };
}

/** Call when a registered player starts playing. Pauses every other player outside its group. */
export function claimPlayback(id: symbol): void {
  const self = entries.get(id);
  if (!self) return;
  for (const [otherId, other] of entries) {
    if (otherId === id) continue;
    if (self.group !== null && other.group === self.group) continue;
    other.player.pause();
  }
  activeId = id;
  emit();
}

/** Call when a registered player stops, so the active marker clears. */
export function releasePlayback(id: symbol): void {
  if (activeId === id) {
    activeId = null;
    emit();
  }
}

export function getActivePlayback(): symbol | null {
  return activeId;
}

/** Subscribe to changes of the active player. Returns an unsubscribe function. */
export function subscribePlayback(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Test helper: forget every player. */
export function resetPlaybackForTests(): void {
  entries.clear();
  activeId = null;
  listeners.clear();
}
