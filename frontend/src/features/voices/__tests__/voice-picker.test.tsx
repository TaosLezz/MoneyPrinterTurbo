import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { VoiceOut } from "../api";

const voices: VoiceOut[] = [
  { id: "ly", name: "Ly", provider: "vieneu", engine: "vieneu", language: "Tiếng Việt", kind: "tts", source: "local", state: "ready", reason: "", action: "", licence: null, preview: null, adjustable: [], favourite: false, recent: false, style: [], region: null, gender: null } as VoiceOut,
  { id: "ed", name: "Edge Nam", provider: "edge", engine: "edge", kind: "tts", source: "api", state: "missing_key", reason: "Thiếu khóa", action: "", licence: null, preview: null, adjustable: [], favourite: false, recent: false, style: [], region: null, gender: null } as VoiceOut,
];

vi.mock("../api", async (orig) => ({
  ...(await orig<typeof import("../api")>()),
  useAllVoices: () => ({ data: { items: voices, total: 2 }, isPending: false, isError: false, refetch: () => {} }),
}));

import { VoicePicker } from "../voice-picker";

function renderPicker(props: Partial<Parameters<typeof VoicePicker>[0]> = {}) {
  const onChange = vi.fn();
  const qc = new QueryClient();
  render(
    <QueryClientProvider client={qc}>
      <VoicePicker id="pick" label="Giọng đọc" value={null} onChange={onChange} {...props} />
    </QueryClientProvider>,
  );
  return { onChange };
}

describe("VoicePicker", () => {
  it("offers only the scoped engine and chooses with Enter", async () => {
    const { onChange } = renderPicker({ scope: { engine: "vieneu" } });
    await userEvent.click(screen.getByRole("button", { name: "Giọng đọc" }));
    const box = await screen.findByRole("listbox");
    expect(box.textContent).toContain("Ly");
    expect(box.textContent).not.toContain("Edge Nam");
    box.focus();
    await userEvent.keyboard("{Enter}");
    expect(onChange).toHaveBeenCalledWith("ly", expect.objectContaining({ id: "ly" }));
  });

  it("keeps catalogue details and preview for a role and excludes unrelated voices", async () => {
    const { onChange } = renderPicker({ scope: { choices: [{ ...voices[0]!, name: "Short name" }] } });
    await userEvent.click(screen.getByRole("button", { name: "Giọng đọc" }));
    expect(await screen.findByRole("button", { name: "Nghe thử Ly" })).toBeEnabled();
    expect(screen.getByRole("listbox")).not.toHaveTextContent("Edge Nam");
    await userEvent.click(screen.getByRole("button", { name: "Chọn Ly" }));
    expect(onChange).toHaveBeenCalledWith("ly", voices[0]);
  });

  it("finds a role-only voice without accents and passes its exact ID", async () => {
    const voice = { ...voices[0]!, id: "v3:Thanh Bình", name: "Thanh Bình" };
    const { onChange } = renderPicker({ scope: { choices: [voice] } });
    await userEvent.click(screen.getByRole("button", { name: "Giọng đọc" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Tìm giọng" }), "thanh binh");
    expect(screen.queryByRole("button", { name: /Nghe thử/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Chọn Thanh Bình" }));
    expect(onChange).toHaveBeenCalledWith(voice.id, voice);
  });

  it("can return to automatic even when the role has no remaining choices", async () => {
    const onClear = vi.fn();
    renderPicker({ scope: { choices: [] }, value: "ly", placeholder: "Tự chọn giọng", onClear });
    await userEvent.click(screen.getByRole("button", { name: "Giọng đọc" }));
    expect(screen.queryByRole("listbox")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Tự chọn giọng" }));
    expect(onClear).toHaveBeenCalledOnce();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("does not choose an unavailable voice", async () => {
    const { onChange } = renderPicker();
    await userEvent.click(screen.getByRole("button", { name: "Giọng đọc" }));
    const box = await screen.findByRole("listbox");
    box.focus();
    await userEvent.keyboard("{ArrowDown}{ArrowDown}{Enter}");
    expect(onChange).not.toHaveBeenCalledWith("ed", expect.anything());
  });
});

it("shows the sample rights and F5 licence beside the selected profile", () => {
  const profile = { ...voices[0]!, id: "f5:sample", kind: "profile" as const };
  renderPicker({ value: profile.id, scope: { choices: [profile] } });
  expect(screen.getByRole("status")).toHaveTextContent("Chỉ dùng giọng mẫu khi được phép");
  expect(screen.getByRole("status")).toHaveTextContent("CC BY-NC-SA 4.0 · Chỉ dùng phi thương mại");
});
