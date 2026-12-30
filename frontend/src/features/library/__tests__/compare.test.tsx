import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { CompareBody } from "../bulk-bar";

vi.mock("../api", () => ({
  useLibraryCompare: (ids: string[]) => {
    const review = { flagged: "2", has_voice_report: true };
    const media = ids.length === 2 ? { url: "/video.mp4" } : null;
    const versions = [
      { body: "Một\nHai", exports: [review] },
      { body: "Ba\nBốn", exports: [], used_in: [review] },
      { body: "", exports: [] },
      { body: "Năm", exports: [{ flagged: "", has_voice_report: true }] },
    ];
    return { data: { items: ids.map((id, i) => ({ id, title: id, kind: "video", media, ...versions[i] })) } };
  },
}));

it.each([2, 4])("marks only the exporting version's QC lines in a %i-item comparison", (count) => {
  const onOpen = vi.fn();
  const ids = ["a", "b", "c", "d"].slice(0, count);
  const { container } = render(<CompareBody ids={ids} onOpen={onOpen} />);
  expect(screen.getByText("Cần nghe lại câu 2")).toBeVisible();
  expect(container.querySelectorAll("mark")).toHaveLength(1);
  expect(screen.getByText("Hai").tagName).toBe("MARK");
  expect(screen.getByText("Chưa có báo cáo giọng đọc.")).toBeVisible();
  if (count === 4) expect(screen.getByText("Chưa có lời đọc.")).toBeVisible();
  fireEvent.click(screen.getAllByRole("button", { name: "Xem bản này" })[1]);
  expect(onOpen).toHaveBeenCalledWith("b");
});
