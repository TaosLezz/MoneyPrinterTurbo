import { QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { DRAFT_KEY, DRAFT_VERSION, isCreateInput } from "@/features/create/state";
import * as sources from "@/features/create-sources/state";
import { readDraft, writeDraft } from "@/lib/drafts";
import { makeQueryClient } from "@/lib/query-client";
import type { VoiceOut } from "../api";
import { CompareTray } from "../compare-tray";
import { useNewVideoVoice } from "../new-video-voice";

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

it("puts the voice into the drafts of both create screens and finds it again", () => {
  writeDraft(window.localStorage, sources.DRAFT_KEY, sources.DRAFT_VERSION, { ...sources.DEFAULT_PARAMS, video_subject: "Vàng", voice_mode: "none" });
  const first = renderHook(() => useNewVideoVoice());
  expect(first.result.current[0]).toBeNull();
  act(() => first.result.current[1]("vi-VN-HoaiMyNeural-Female"));
  expect(readDraft(window.localStorage, DRAFT_KEY, DRAFT_VERSION, isCreateInput)?.data.voice).toBe("vi-VN-HoaiMyNeural-Female");
  const steps = readDraft(window.localStorage, sources.DRAFT_KEY, sources.DRAFT_VERSION, sources.isParams)?.data;
  expect(steps).toMatchObject({ video_subject: "Vàng", voice_mode: "tts", voice_name: "vi-VN-HoaiMyNeural-Female" });
  first.unmount();
  expect(renderHook(() => useNewVideoVoice()).result.current[0]).toBe("vi-VN-HoaiMyNeural-Female");
});

it("shows one waiting card per voice while the comparison runs", async () => {
  const voice = (id: string, name: string) => ({ id, name, language: "vi-VN", source: "local", state: "ready", kind: "tts", provider: "VieNeu" }) as VoiceOut;
  const results = [{ voice_id: "a", name: "Ly", error: "" }, { voice_id: "b", name: "Mai", error: "" }];
  vi.stubGlobal("fetch", async (request: Request) => Response.json(
    request.method === "POST" ? { state: "job", job_id: "j", job_ids: ["j"] } : { state: "running", results, error: "" },
  ));
  render(<QueryClientProvider client={makeQueryClient()}>
    <CompareTray voices={[voice("a", "Ly"), voice("b", "Mai")]} onRemove={vi.fn()} onClear={vi.fn()} sample="Xin chào" onSampleChange={vi.fn()} />
  </QueryClientProvider>);
  await userEvent.click(screen.getByRole("button", { name: "So sánh 2 giọng" }));
  expect(await screen.findAllByText("Đang tạo")).toHaveLength(2);
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  expect(screen.queryByText("Không có âm thanh cho giọng này.")).toBeNull();
});
