"use client";

import { create } from "zustand";

/** Live state of the shared connections. Not persisted: it is only true while open. */
type Connection = {
  streamConnected: boolean;
  setStreamConnected: (connected: boolean) => void;
};

export const useConnection = create<Connection>()((set) => ({
  streamConnected: false,
  setStreamConnected: (streamConnected) => set({ streamConnected }),
}));
