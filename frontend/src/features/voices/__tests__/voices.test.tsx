import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { VoiceList } from "../voice-list";
import { languageFacets, orderForList, voiceMatches } from "../facets";
import type { VoiceOut } from "../api";

function voice(over: Partial<VoiceOut>): VoiceOut {
  return {
    id: "v1", name: "Quỳnh Anh", provider: "edge", engine: "edge", language: "vi-VN", region: "Miền Bắc",
    gender: "Nữ", style: ["Tin tức"], kind: "tts", source: "api", state: "ready", reason: "", action: "",
    licence: null, preview: null, adjustable: [], favourite: false, recent: false, ...over,
  } as VoiceOut;
}

const items: VoiceOut[] = [
  voice({ id: "a", name: "An" }),
  voice({ id: "b", name: "Bình", state: "missing_key", reason: "Thiếu khóa", action: "Nhập khóa" }),
  voice({ id: "c", name: "Cúc", language: "en-US", provider: "local", source: "local" }),
];

function Harness({ onChoose = vi.fn(), onFav = vi.fn() }: { onChoose?: (v: VoiceOut) => void; onFav?: (v: VoiceOut) => void }) {
  const [active, setActive] = useState<string | null>("a");
  return <VoiceList items={items} activeId={active} onActiveChange={setActive} onChoose={onChoose} onToggleFavourite={onFav} />;
}

describe("VoiceList keyboard", () => {
  it("moves with arrows, keeps unavailable voices after ready ones", async () => {
    render(<Harness />);
    const box = screen.getByRole("listbox");
    box.focus();
    // Ready voices first (An, Cúc), then the unavailable Bình.
    await userEvent.keyboard("{ArrowDown}");
    expect(box).toHaveAttribute("aria-activedescendant", expect.stringMatching(/-1$/));
    await userEvent.keyboard("{ArrowDown}");
    expect(box).toHaveAttribute("aria-activedescendant", expect.stringMatching(/-2$/));
    expect(within(box).getByText("Bình").closest("[role=option]")).toHaveAttribute("aria-disabled", "true");
  });

  it("chooses with Enter only when ready, and toggles favourite with F", async () => {
    const onChoose = vi.fn();
    const onFav = vi.fn();
    render(<Harness onChoose={onChoose} onFav={onFav} />);
    const box = screen.getByRole("listbox");
    box.focus();
    await userEvent.keyboard("{Enter}");
    expect(onChoose).toHaveBeenCalledWith(expect.objectContaining({ id: "a" }));
    await userEvent.keyboard("f");
    expect(onFav).toHaveBeenCalledWith(expect.objectContaining({ id: "a" }));
  });

  it("Space calls onPlay for the active voice", async () => {
    const onPlay = vi.fn();
    render(<VoiceList items={items} activeId="a" onActiveChange={() => {}} onPlay={onPlay} />);
    const box = screen.getByRole("listbox");
    box.focus();
    await userEvent.keyboard(" ");
    expect(onPlay).toHaveBeenCalledWith(expect.objectContaining({ id: "a" }));
  });
});

describe("facets and search", () => {
  it("puts Vietnamese first and counts languages", () => {
    const f = languageFacets(items);
    expect(f[0]?.code).toBe("vi-VN");
    expect(f[0]?.count).toBe(2);
  });

  it("orders ready before unavailable", () => {
    const { ready, other } = orderForList(items);
    expect(ready.map((v) => v.id)).toEqual(["a", "c"]);
    expect(other.map((v) => v.id)).toEqual(["b"]);
  });

  it("searches without diacritics across name and language", () => {
    expect(voiceMatches(voice({ name: "Quỳnh Anh" }), "quynh")).toBe(true);
    expect(voiceMatches(items[2]!, "tieng viet")).toBe(false);
    expect(voiceMatches(items[0]!, "tieng viet")).toBe(true);
    expect(voiceMatches(voice({ style: ["Tin tức"] }), "tin tuc")).toBe(true);
  });
});
