import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { SectionBoundary } from "@/components/layout/section-boundary";

function Broken({ fail }: { fail: boolean }) {
  if (fail) throw new Error("boom");
  return <p>phần ổn</p>;
}

describe("SectionBoundary", () => {
  it("isolates a failing section and offers a retry", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    let fail = true;
    const { rerender } = render(
      <>
        <SectionBoundary title="Gần đây"><Broken fail={fail} /></SectionBoundary>
        <p>phần khác vẫn chạy</p>
      </>,
    );
    expect(screen.getByText("Phần gần đây chưa hiện được.")).toBeInTheDocument();
    expect(screen.getByText("phần khác vẫn chạy")).toBeInTheDocument();
    // The cause is fixed upstream first (the parent passes new props), then the person retries.
    fail = false;
    rerender(
      <>
        <SectionBoundary title="Gần đây"><Broken fail={fail} /></SectionBoundary>
        <p>phần khác vẫn chạy</p>
      </>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(screen.getByText("phần ổn")).toBeInTheDocument();
  });
});
