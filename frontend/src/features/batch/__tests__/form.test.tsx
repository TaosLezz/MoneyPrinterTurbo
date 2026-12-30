import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { BatchForm, EarlierBatches } from "../form";

let paid = false;
const submit = vi.fn();
const local = { style: "local", state: "ready", max_count: 10, may_charge: true };
const creative = { ...local, style: "creative", max_count: 50 };
const writer = { model: "one", price_signature: "first" };
vi.mock("@/features/creative/api", () => ({
  useWriters: () => ({ data: { writers: [writer], paid: ["paid"] } }),
}));

vi.mock("../api", () => ({
  useStyleOptions: () => ({ data: [
    { ...local, ratios: ["9:16"], seconds: { max: 60 }, may_charge: paid },
    { ...local, style: "sitcom", ratios: ["16:9"], may_charge: false },
    { ...local, style: "stock", ratios: ["9:16", "16:9"], may_charge: false },
    ...(paid ? [creative] : []),
  ] }),
  useCreateBatch: () => ({ mutate: submit }),
  usePlanVoice: () => ({}),
  useWriteAngles: () => ({}),
  useBatches: () => ({
    data: [6, 5, 4, 3, 2, 1].map((n) => ({
      id: String(n), topic: `Lô ${n}`, created_at: `2026-01-0${n}T11:00:00`, done: 0, total: 2, state: "ready",
    })),
  }),
}));
vi.mock("@/features/voices/voice-picker", () => ({
  VoicePicker: ({ label, placeholder }: { label: string; placeholder: string }) =>
    <button aria-label={label}>{placeholder}</button>,
}));

afterEach(() => { paid = false; vi.unstubAllGlobals(); });

it("initializes five editable ideas when Studio Việt is automatically selected", () => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  render(<BatchForm onCreated={vi.fn()} />);
  expect(screen.getByRole("radio", { name: /Studio Việt/, checked: true })).toBeDefined();
  fireEvent.change(screen.getByRole("textbox", { name: /Chủ đề/ }), { target: { value: "Vàng" } });
  const rows = screen.getAllByRole<HTMLInputElement>("textbox", { name: /^Video \d$/ });
  expect(rows.map((row) => row.value)).toEqual(Array(5).fill("Vàng"));
  rows.forEach((row, i) => fireEvent.change(row, { target: { value: `Ý tưởng ${i}` } }));
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Tạo lô" }).disabled).toBe(false);
  expect(screen.getAllByRole("button", { name: /Tự động/ })).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Thêm video" }));
  expect(screen.getByRole<HTMLInputElement>("spinbutton").value).toBe("6");
  fireEvent.click(screen.getAllByRole("button", { name: "Bỏ" })[0]);
  expect(screen.getByRole<HTMLInputElement>("spinbutton").value).toBe("5");
});

it("marks no empty idea as a mistake before there is a topic", () => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  render(<BatchForm onCreated={vi.fn()} />);
  expect(screen.queryByText("Nhập ý tưởng.")).toBeNull();
  fireEvent.change(screen.getByRole("textbox", { name: /Chủ đề/ }), { target: { value: "Vàng" } });
  fireEvent.change(screen.getByRole("textbox", { name: "Video 2" }), { target: { value: "" } });
  expect(screen.getAllByText("Nhập ý tưởng.")).toHaveLength(1);
});

it("shows only the first five dated batches and links to history", () => {
  render(<EarlierBatches />);
  const rows = within(screen.getByRole("list", { name: "Các lô trước" })).getAllByRole("listitem");
  expect(rows).toHaveLength(5);
  expect(rows[0].textContent).toContain("06/01/2026");
  expect(within(rows[0]).getByRole("link", { name: "Mở" }).getAttribute("href")).toBe("/create/batch?id=6");
  expect(screen.getByRole("link", { name: "Xem lịch sử" }).getAttribute("href")).toBe("/history");
});

it.each(["engine", "count", "length", "writer", "price"])("clears paid consent on %s changes", (change) => {
  paid = true;
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  const form = <BatchForm onCreated={vi.fn()} prefill={{ engine: "local", topic: "Vàng" }} />;
  const { rerender } = render(form);
  const tick = () => screen.getByRole("checkbox", { name: /AI trả phí/ });
  fireEvent.click(tick());
  expect(tick().getAttribute("aria-checked")).toBe("true");
  if (change === "engine") fireEvent.click(screen.getByRole("radio", { name: /Phim hoạt hình AI/ }));
  if (change === "count") fireEvent.click(screen.getByRole("radio", { name: "3" }));
  if (change === "length") fireEvent.click(screen.getByRole("radio", { name: "45" }));
  if (change === "writer") writer.model = "two";
  if (change === "price") writer.price_signature = "second";
  rerender(<BatchForm onCreated={vi.fn()} />);
  expect(tick().getAttribute("aria-checked")).toBe("false");
});

it.each([
  ["local", 200, "9:16", 60],
  ["sitcom", 80, "16:9", 90],
] as const)("uses the fixed frame and validates %s ideas before start", (engine, limit, ratio, seconds) => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  render(<BatchForm onCreated={vi.fn()} prefill={{ engine, topic: "Vàng", count: 1, ratio: "1:1", seconds: 90 }} />);
  expect(screen.queryByRole("radio", { name: ratio })).toBeNull();
  expect(screen.getByText(ratio)).toBeDefined();
  expect(screen.getByText(engine === "local" ? "1 video · 60 giây · 9:16" : "1 video · 16:9")).toBeDefined();
  if (engine === "sitcom") expect(screen.getByText(/Độ dài gợi ý/)).toBeDefined();
  else expect(screen.queryByRole("radio", { name: "90" })).toBeNull();
  const row = screen.getByRole("textbox", { name: "Video 1" });
  fireEvent.change(row, { target: { value: "ế".repeat(limit + 1) } });
  expect(screen.getByText(`${limit + 1}/${limit}`)).toBeDefined();
  expect(screen.getByText(`Rút gọn còn tối đa ${limit} ký tự.`)).toBeDefined();
  expect(screen.queryByRole("button", { name: "Tạo lô" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Sửa ý tưởng video 1" }));
  expect(document.activeElement).toBe(row);
  fireEvent.change(row, { target: { value: "ế".repeat(limit) } });
  fireEvent.click(screen.getByRole("button", { name: "Tạo lô" }));
  expect(submit).toHaveBeenLastCalledWith(expect.objectContaining({
    options: expect.objectContaining({ aspect_ratio: ratio, seconds }),
  }), expect.anything());
});

it("keeps the classic frame selectable and length only as a writing suggestion", () => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  render(<BatchForm onCreated={vi.fn()} prefill={{ engine: "classic", count: 3 }} />);
  fireEvent.click(screen.getByRole("radio", { name: "16:9" }));
  expect(screen.getByText("3 video · 16:9")).toBeDefined();
  expect(screen.getByText(/Độ dài gợi ý/)).toBeDefined();
});

it("rounds a Studio Việt prefill to five seconds and selects the displayed value", () => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  render(<BatchForm onCreated={vi.fn()} prefill={{ engine: "local", count: 1, seconds: 22 }} />);
  expect(screen.getByRole("radio", { name: "20", checked: true })).toBeDefined();
  expect(screen.getByText("1 video · 20 giây · 9:16")).toBeDefined();
});
