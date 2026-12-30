import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { LatestVideo } from "../latest";

it("does not probe a missing sample and uses only the URL from options", () => {
  const client = new QueryClient();
  client.setQueryData(["local", "newest"], { projects: [] });
  const request = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response());
  const view = (sampleUrl: string | null) => (
    <QueryClientProvider client={client}><LatestVideo sampleUrl={sampleUrl} /></QueryClientProvider>
  );
  try {
    const { container, rerender } = render(view(null));
    expect(container.querySelector("video")).toBeNull();
    rerender(view("/api/v1/studio/media/vn-outputs/JuniorAI-01.mp4"));
    expect(screen.getByText("Video mẫu")).toBeVisible();
    expect(container.querySelector("video")).toHaveAttribute("src", "/api/v1/studio/media/vn-outputs/JuniorAI-01.mp4");
    expect(request).not.toHaveBeenCalled();
  } finally {
    request.mockRestore();
  }
});
