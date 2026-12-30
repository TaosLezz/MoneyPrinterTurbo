import { afterEach, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { BackupPanel } from "../BackupPanel";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
afterEach(() => vi.unstubAllGlobals());

const reply = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });
const file = (name: string) => new File([JSON.stringify({ name })], name, { type: "application/json" });

it("forgets the first preset when the next file is something else", async () => {
  const preset = { count: 3, params: { video_aspect: "9:16" }, unknown: [], excluded: [], invalid: [] };
  const fetched = vi.fn()
    .mockResolvedValueOnce(reply(400, { message: "Không phải file cài đặt." }))
    .mockResolvedValueOnce(reply(200, preset))
    .mockResolvedValueOnce(reply(400, { message: "Không phải file cài đặt." }))
    .mockResolvedValueOnce(reply(400, { message: "Không phải mẫu." }));
  vi.stubGlobal("fetch", fetched);
  render(<QueryClientProvider client={new QueryClient()}><BackupPanel /></QueryClientProvider>);
  const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;

  await userEvent.upload(input, file("preset.json"));
  const open = await screen.findByRole("button", { name: "Mở trong Tạo video" });
  expect(open).toBeEnabled();

  await userEvent.upload(input, file("other.json"));
  await screen.findByText(/Không phải file cài đặt/);
  await waitFor(() => expect(screen.queryByRole("button", { name: "Mở trong Tạo video" })).toBeNull());
  expect(fetched).toHaveBeenCalledTimes(4);
});
