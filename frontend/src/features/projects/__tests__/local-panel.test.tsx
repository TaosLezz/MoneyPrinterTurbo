import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Job } from "@/types/job";
import { LocalEnginePanel } from "../local-panel";

afterEach(() => vi.unstubAllGlobals());

const show = (status: number) => {
  const asked = vi.fn(async () => Response.json({ message: "Không tìm thấy lượt dựng này." }, { status }));
  vi.stubGlobal("fetch", asked);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = render(
    <QueryClientProvider client={client}><LocalEnginePanel job={{ id: "vietnamese:old" } as Job} /></QueryClientProvider>,
  );
  return { asked, view };
};

it("says nothing about a run that never had a report, and still names a real failure", async () => {
  const { view } = show(404);
  await waitFor(() => expect(view.container).toBeEmptyDOMElement());
  view.unmount();
  show(500);
  expect(await screen.findByText(/Không còn theo dõi được lượt này/)).toBeVisible();
});
