import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { studioFetch } from "@/lib/api/http";
import { ShellNotices } from "./shell-notices";

vi.mock("@/lib/api/http", () => ({ studioFetch: vi.fn() }));
const answer = vi.mocked(studioFetch);

function show(collapsed = false) {
  const client = new QueryClient();
  return render(
    <QueryClientProvider client={client}>
      <ShellNotices collapsed={collapsed} />
    </QueryClientProvider>,
  );
}

describe("ShellNotices", () => {
  beforeEach(() => answer.mockReset());

  it("names the fullest disk and links to its place in the settings", async () => {
    answer.mockResolvedValue({
      low_disks: [
        { label: "A", free_gb: 21.4, total_gb: 200, low: true },
        { label: "B", free_gb: 7.9, total_gb: 100, low: true },
      ],
      update: null,
    });
    show();
    const link = await screen.findByRole("link", { name: "Ổ đĩa còn 7 GB" });
    expect(link.getAttribute("href")).toBe("/settings/studio");
    expect(screen.getAllByRole("link")).toHaveLength(1);
  });

  it("keeps its name when the sidebar is collapsed, and opens a release in a new tab", async () => {
    answer.mockResolvedValue({ low_disks: [], update: { version: "9.9.9", url: "https://github.com/x/releases/latest" } });
    show(true);
    const link = await screen.findByRole("link", { name: "Có bản mới 9.9.9" });
    expect(link.getAttribute("rel")).toContain("noopener");
  });

  it("is silent when there is nothing to say", async () => {
    answer.mockResolvedValue({ low_disks: [], update: null });
    const { container } = show();
    await waitFor(() => expect(answer).toHaveBeenCalled());
    expect(container.textContent).toBe("");
  });
});
