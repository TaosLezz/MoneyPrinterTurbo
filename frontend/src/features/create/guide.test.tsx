import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { usePreferences } from "@/stores/preferences";
import { Guide } from "./guide";

let query = "";
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(query) }));
vi.mock("@/lib/api/http", () => ({ studioFetch: vi.fn(async () => ({ items: [{ id: "writer", state: "missing" }], checked_at: 0 })) }));

function show(firstVisit: boolean) {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <Guide firstVisit={firstVisit} stockReady />
    </QueryClientProvider>,
  );
}

describe("Guide", () => {
  beforeEach(() => {
    query = "";
    usePreferences.setState({ guideClosed: false });
  });

  it("is there on the first visit and stays away once it is closed", async () => {
    const { unmount } = show(true);
    expect(screen.getByRole("heading", { name: "Chuẩn bị một lần" })).toBeDefined();
    expect(screen.getByRole("link", { name: "Chọn dịch vụ" }).getAttribute("href")).toBe("/settings/llm");
    await userEvent.click(screen.getByRole("button", { name: "Đóng hướng dẫn" }));
    unmount();
    show(true);
    expect(screen.queryByRole("heading")).toBeNull();
  });

  it("does not show to someone who has projects, but opens when asked for", () => {
    const { unmount } = show(false);
    expect(screen.queryByRole("heading")).toBeNull();
    unmount();
    usePreferences.setState({ guideClosed: true });
    query = "guide=1";
    show(false);
    expect(screen.getByRole("heading", { name: "Chuẩn bị một lần" })).toBeDefined();
  });
});
