import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { makeQueryClient } from "@/lib/query-client";
import { SourcesBody } from "../sources-sheet";

function openSources() {
  const report = vi.fn();
  const client = makeQueryClient(report);
  client.setQueryData(["library", "sources"], { sources: [], errors: [] });
  vi.stubGlobal("fetch", async () => Response.json({
    message: "Ổ đĩa đầy.", data: { hint: "Dọn bớt tệp." },
  }, { status: 500 }));
  render(<QueryClientProvider client={client}><SourcesBody /></QueryClientProvider>);
  return report;
}

it("shows a failed library backup once", async ({ onTestFinished }) => {
  onTestFinished(() => { vi.unstubAllGlobals(); });
  const report = openSources();
  await userEvent.click(screen.getByRole("button", { name: "Sao lưu chỉ mục" }));
  expect(await screen.findAllByText("Ổ đĩa đầy. Dọn bớt tệp.")).toHaveLength(1);
  expect(report).not.toHaveBeenCalled();
});

it("reports a failed rescan globally when there is no inline error", async ({ onTestFinished }) => {
  onTestFinished(() => { vi.unstubAllGlobals(); });
  const report = openSources();
  await userEvent.click(screen.getByRole("button", { name: "Quét lại" }));
  await waitFor(() => expect(report).toHaveBeenCalledTimes(1));
  expect(report).toHaveBeenCalledWith(expect.objectContaining({ message: "Ổ đĩa đầy.", hint: "Dọn bớt tệp." }), "mutation");
  expect(screen.queryByText(/Ổ đĩa đầy/)).toBeNull();
});
