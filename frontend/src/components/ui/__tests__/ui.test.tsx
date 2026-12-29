import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { SecretField } from "../secret-field";
import { Combobox, type ComboboxOption } from "../combobox";
import { NumberField, clampNumber, parseNumber } from "../number-field";
import { ConfirmDialog } from "../confirm-dialog";
import { SegmentedControl } from "../segmented-control";
import { matchesQuery, foldText } from "../search-text";

describe("SecretField", () => {
  it("shows masked value when saved, and replace opens an empty input", async () => {
    const onSave = vi.fn();
    render(<SecretField id="k" maskedValue="sk-…abcd" onSave={onSave} onClear={() => {}} />);
    expect(screen.getByText("sk-…abcd")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Thay" }));
    const input = document.getElementById("k") as HTMLInputElement;
    expect(input.value).toBe("");
  });

  it("saves once, then forgets the typed value", async () => {
    const onSave = vi.fn();
    render(<SecretField id="k2" onSave={onSave} onClear={() => {}} />);
    const input = document.getElementById("k2") as HTMLInputElement;
    expect(input.type).toBe("password");
    await userEvent.type(input, "  sk-secret-123  ");
    await userEvent.click(screen.getByRole("button", { name: "Lưu" }));
    expect(onSave).toHaveBeenCalledWith("sk-secret-123");
    expect((document.getElementById("k2") as HTMLInputElement).value).toBe("");
  });

  it("keeps Save disabled while the draft is blank", () => {
    render(<SecretField id="k3" onSave={() => {}} onClear={() => {}} />);
    expect(screen.getByRole("button", { name: "Lưu" })).toBeDisabled();
  });
});

const cities: ComboboxOption[] = [
  { value: "hn", label: "Hà Nội" },
  { value: "hcm", label: "TP. Hồ Chí Minh" },
  { value: "dn", label: "Đà Nẵng" },
];

describe("Combobox", () => {
  it("finds items ignoring Vietnamese diacritics", async () => {
    render(<Combobox id="c" label="Thành phố" options={cities} value={null} onValueChange={() => {}} />);
    await userEvent.click(screen.getByRole("combobox", { name: "Thành phố" }));
    await userEvent.type(screen.getByRole("combobox", { name: "Thành phố" }), "ha noi");
    const list = screen.getByRole("listbox");
    expect(within(list).getAllByRole("option")).toHaveLength(1);
    expect(within(list).getByText("Hà Nội")).toBeInTheDocument();
  });

  it("selects with arrow keys and Enter, closes with Escape", async () => {
    const onChange = vi.fn();
    render(<Combobox id="c2" label="Thành phố" options={cities} value={null} onValueChange={onChange} />);
    const input = screen.getByRole("combobox", { name: "Thành phố" });
    await userEvent.click(input);
    await userEvent.keyboard("{ArrowDown}{Enter}");
    expect(onChange).toHaveBeenCalledWith("hcm");
    await userEvent.click(input);
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).toBeNull();
  });
});

describe("NumberField helpers and keyboard", () => {
  it("clamps and parses comma decimals", () => {
    expect(clampNumber(50, 0, 10)).toBe(10);
    expect(clampNumber(-3, 0, 10)).toBe(0);
    expect(parseNumber("1,5")).toBe(1.5);
    expect(parseNumber("")).toBeNull();
    expect(parseNumber("abc")).toBeNull();
  });

  it("ArrowUp increments by step and stays within max", async () => {
    const Wrapper = () => {
      const [v, setV] = useState<number | null>(9);
      return <NumberField id="n" value={v} onValueChange={setV} min={0} max={10} step={1} />;
    };
    render(<Wrapper />);
    const input = screen.getByRole("spinbutton");
    input.focus();
    await userEvent.keyboard("{ArrowUp}{ArrowUp}");
    expect(input).toHaveAttribute("aria-valuenow", "10");
  });
});

describe("ConfirmDialog", () => {
  it("names the object and calls onConfirm", async () => {
    const onConfirm = vi.fn();
    const onOpenChange = vi.fn();
    render(<ConfirmDialog open onOpenChange={onOpenChange} title="Xóa video «Biển Đông»?" confirmLabel="Xóa video" danger onConfirm={onConfirm} />);
    expect(screen.getByRole("dialog", { name: "Xóa video «Biển Đông»?" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Xóa video" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole("button", { name: "Hủy" }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});

describe("SegmentedControl", () => {
  it("moves selection with arrow keys", async () => {
    const onChange = vi.fn();
    render(<SegmentedControl label="Tỷ lệ" value="916" onValueChange={onChange} options={[{ value: "916", label: "9:16" }, { value: "169", label: "16:9" }, { value: "11", label: "1:1" }]} />);
    screen.getByRole("radio", { name: "9:16" }).focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(onChange).toHaveBeenCalledWith("169");
  });
});

describe("search-text", () => {
  it("folds Vietnamese", () => {
    expect(foldText("Đà Nẵng")).toBe("da nang");
    expect(matchesQuery("TP. Hồ Chí Minh", "ho chi")).toBe(true);
    expect(matchesQuery("Hà Nội", "hue")).toBe(false);
  });
});
