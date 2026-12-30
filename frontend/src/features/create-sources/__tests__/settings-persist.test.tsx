import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { useSettingPersist } from "../settings-persist";

function open(status = "saved") {
  const client = new QueryClient();
  const saved = vi.fn();
  const fetch = vi.fn<(request: Request) => Promise<Response>>(async () => Response.json({ status }, { status: status === "error" ? 422 : 200 }));
  vi.stubGlobal("fetch", fetch);
  const { result } = renderHook(() => useSettingPersist(saved), {
    wrapper: ({ children }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>,
  });
  return { result, fetch, saved };
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("does not patch on mount and rechecks after each single-key patch", async () => {
  const { result, fetch, saved } = open();
  expect(fetch).not.toHaveBeenCalled();
  act(() => {
    result.current.persist("app.jalapeno_video_model", "HappyWan", true);
    result.current.persist("app.jalapeno_video_resolution", "720p", true);
  });
  await waitFor(() => expect(saved).toHaveBeenCalledTimes(2));
  expect(fetch).toHaveBeenCalledTimes(2);
  const [first, second] = fetch.mock.calls.map(([request]) => request);
  expect(first.method).toBe("PATCH");
  expect(new URL(first.url).pathname).toBe("/api/v1/studio/settings");
  expect((await first.json()).changes).toEqual({ "app.jalapeno_video_model": "HappyWan" });
  expect((await second.json()).changes).toEqual({ "app.jalapeno_video_resolution": "720p" });
});

it("coalesces text edits and ignores non-app paths", async () => {
  vi.useFakeTimers();
  const { result, fetch } = open();
  await act(async () => {
    result.current.persist("ui.preset_song", "song", true);
    result.current.persist("app.useapi_kling_tts_emotion", "ha", false);
    result.current.persist("app.useapi_kling_tts_emotion", "happy", false);
    await vi.advanceTimersByTimeAsync(600);
  });
  expect(fetch).toHaveBeenCalledTimes(1);
  expect((await fetch.mock.calls[0][0].json()).changes).toEqual({ "app.useapi_kling_tts_emotion": "happy" });
});

it.each(["pending", "error"])("reports %s without treating it as a saved edit", async (status) => {
  const { result, saved } = open(status);
  const path = "app.useapi_music_model";
  act(() => result.current.persist(path, "music", true));
  await waitFor(() => expect(result.current.errorOf(path)).toBeTruthy());
  expect(saved).not.toHaveBeenCalled();
});
