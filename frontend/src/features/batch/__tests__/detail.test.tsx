import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { BatchView } from "../detail";

const items = [1, 2].map((n) => ({
  n, state: "done", idea: `Chủ đề ${n}`, voice: "Ly", child_id: `run-${n}`, score: n === 2 ? 8 : null,
  film: { url: `/film-${n}.mp4`, poster: `/poster-${n}.jpg`, download: `/film-${n}.mp4?download=1` },
}));
const batch = {
  id: "batch", engine: "local", phase: "done", state: "partial", total: 3, done: 2, topic: "Vàng",
  options: { aspect_ratio: "9:16" }, warnings: [],
  items: [...items, { n: 3, state: "failed", idea: "Chủ đề 3", error: "Thiếu cảnh quay." }],
};
let paid = false;
vi.mock("@/features/creative/api", () => ({ useWriters: () => ({ data: { paid: paid ? ["writer"] : [] } }) }));
vi.mock("../api", () => ({
  useBatch: () => ({ data: batch }),
  useAddItem: () => ({}), useBuildBatch: () => ({}), useCancelBatch: () => ({}),
  useEditItem: () => ({}), useRemoveItem: () => ({}), useRetryItem: () => ({}), useCancelItem: () => ({}),
}));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  batch.engine = "local";
  paid = false;
  vi.unstubAllGlobals();
});

it("puts failures first, shows only reported scores and creates no inline videos", () => {
  paid = true;
  render(<BatchView id={batch.id} />);
  const rows = screen.getAllByRole("listitem");
  expect(rows[0].textContent).toContain("Thiếu cảnh quay.");
  expect(within(rows[0]).getByRole("button", { name: "Dựng lại" })).toBeDefined();
  expect(screen.getByRole("status").textContent).toBe("2 / 3 xong · 1 lỗi");
  expect(rows[1].textContent).toMatch(/Xong ·/);
  expect(rows[1].textContent).not.toContain("Điểm");
  expect(rows[2].textContent).toContain("Điểm: 8");
  expect(document.querySelectorAll("video")).toHaveLength(0);
  expect(document.querySelectorAll('img[loading="lazy"]')).toHaveLength(2);
  expect(screen.queryByRole("checkbox")).toBeNull();
});

it("requires fresh approval only for a paid creative writer", () => {
  batch.engine = "creative";
  const { rerender } = render(<BatchView id={batch.id} />);
  expect(screen.queryByRole("checkbox")).toBeNull();
  paid = true;
  rerender(<BatchView id={batch.id} />);
  const input = screen.getByRole("textbox", { name: "Thêm video" });
  fireEvent.change(input, { target: { value: "Vàng" } });
  const add = screen.getByRole<HTMLButtonElement>("button", { name: "Thêm" });
  expect(add.disabled).toBe(true);
  fireEvent.click(screen.getByRole("checkbox", { name: "Đồng ý dùng AI trả phí" }));
  expect(add.disabled).toBe(false);
  fireEvent.change(input, { target: { value: "Bạc" } });
  expect(add.disabled).toBe(true);
});

it("opens one preview, navigates and links to the displayed project", async () => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => {});
  render(<BatchView id={batch.id} />);
  fireEvent.click(screen.getByRole("button", { name: /^Xem video 1,/ }));
  const dialog = await screen.findByRole("dialog");
  expect(dialog.querySelectorAll("video")).toHaveLength(1);
  expect(dialog.querySelector("video[controls]")).toBeNull();
  fireEvent.click(within(dialog).getByRole("button", { name: "Video sau" }));
  expect(within(dialog).getByRole("link", { name: "Mở dự án" }).getAttribute("href")).toBe("/projects/vietnamese%3Arun-2");
  expect(within(dialog).getByRole("link", { name: "Tải về" }).getAttribute("href")).toBe(items[1].film.download);
});

it("mounts the synchronized pair only after opening comparison", async () => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  render(<BatchView id={batch.id} />);
  for (const button of screen.getAllByRole("button", { name: "Chọn để so sánh" })) fireEvent.click(button);
  expect(screen.getByText("2 video đã chọn")).toBeDefined();
  expect(document.querySelectorAll("video")).toHaveLength(0);
  fireEvent.click(screen.getByRole("button", { name: "So sánh" }));
  const dialog = await screen.findByRole("dialog", { name: "So sánh" });
  expect(dialog.querySelectorAll("video")).toHaveLength(2);
  const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  const pause = vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  fireEvent.click(within(dialog).getByRole("button", { name: "Phát tất cả" }));
  fireEvent.click(await within(dialog).findByRole("button", { name: "Tạm dừng tất cả" }));
  expect(play).toHaveBeenCalledTimes(2);
  expect(pause).toHaveBeenCalledTimes(2);
});

it("blocks building, saving and adding overlong sitcom ideas", () => {
  const idea = "a".repeat(81);
  const original = { ...batch };
  Object.assign(batch, { engine: "sitcom", state: "ready", phase: "ready", items: [{ n: 1, state: "queued", idea }] });
  try {
    render(<BatchView id={batch.id} />);
    expect(screen.queryByRole("button", { name: /^Dựng/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Sửa ý tưởng video 1" }));
    expect(document.activeElement).toBe(screen.getByRole("textbox", { name: "Ý tưởng" }));
    expect(screen.getByText("81/80")).toBeDefined();
    const save = screen.getByRole<HTMLButtonElement>("button", { name: "Lưu" });
    expect(save.disabled).toBe(true);
    fireEvent.change(screen.getByRole("textbox", { name: "Ý tưởng" }), { target: { value: idea.slice(1) } });
    expect(save.disabled).toBe(false);
    fireEvent.change(screen.getByRole("textbox", { name: "Thêm video" }), { target: { value: idea } });
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Thêm" }).disabled).toBe(true);
  } finally {
    Object.assign(batch, original);
  }
});
