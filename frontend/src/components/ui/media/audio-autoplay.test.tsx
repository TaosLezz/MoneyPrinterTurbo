import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { AudioPlayer } from "./AudioPlayer";
import type { MediaRef } from "./types";

const media: MediaRef = { url: "/a.wav", download: "/a.wav", kind: "audio", name: "a.wav", mime: "audio/wav" };
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const play = (result: () => Promise<void>) => vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(result);

it("plays at once only when asked to, and says when the sound has ended", async () => {
  const played = play(async () => {});
  const ended = vi.fn();
  await act(async () => { render(<AudioPlayer media={media} />); });
  expect(played).not.toHaveBeenCalled();
  cleanup();
  await act(async () => { render(<AudioPlayer media={media} autoPlay onEnded={ended} />); });
  expect(played).toHaveBeenCalledTimes(1);
  fireEvent.ended(document.querySelector("audio")!);
  expect(ended).toHaveBeenCalledTimes(1);
});

it.each([["NotAllowedError", false], ["AbortError", false], ["NotSupportedError", true]])("%s shows an error: %s", async (name, shown) => {
  play(async () => { throw new DOMException("x", name); });
  await act(async () => { render(<AudioPlayer media={media} autoPlay />); });
  expect(Boolean(screen.queryByRole("alert"))).toBe(shown);
});
