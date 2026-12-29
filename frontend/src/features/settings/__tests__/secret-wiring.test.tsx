import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { SettingsField } from "../SettingsField";
import type { FieldOut } from "../types";

const secretField = { path: "app.openai_api_key", label: "Khóa API", type: "secret", help: "", required: true,
  options: [], default: null, min: null, max: null, costs: "none", sends: "provider API", group: "openai", group_label: "OpenAI API", runtime_only: false } as unknown as FieldOut;

describe("SettingsField secret wiring", () => {
  it("shows the masked value, never a typed one, and reports only the new key on save", async () => {
    const onChange = vi.fn();
    render(
      <SettingsField field={secretField} value={null} secret={{ set: true, masked: "sk-…abcd" }}
        list={{ count: 0, items: [] }} draft={undefined} dirty={false}
        onChange={onChange} onClear={() => {}} onRevert={() => {}} />,
    );
    expect(screen.getByText("sk-…abcd")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Đổi khóa" }));
    await userEvent.type(document.getElementById("setting-app-openai_api_key") as HTMLInputElement, "sk-new-9999");
    await userEvent.click(screen.getByRole("button", { name: "Dùng khóa này" }));
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith("sk-new-9999");
  });

  it("shows the unsaved hint when a new key is waiting in the draft", () => {
    render(
      <SettingsField field={secretField} value={null} secret={{ set: true, masked: "sk-…abcd" }}
        list={{ count: 0, items: [] }} draft="sk-new-9999" dirty
        onChange={() => {}} onClear={() => {}} onRevert={() => {}} />,
    );
    expect(screen.getByText(/chưa lưu/)).toBeInTheDocument();
    expect(screen.queryByText("sk-…abcd")).toBeNull();
  });
});
