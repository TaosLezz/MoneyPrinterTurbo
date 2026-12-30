import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";
import { CreatePage } from "./index";
import { PlanLine } from "./plan-line";

const plan = {
  style: "local", engine: "local", count: 3, ratio: "9:16", seconds: 60,
  reason: "Studio Việt", warnings: [], problems: [], consent: null,
  voice_id: "", voice_name: "", script_used: false,
  adjustments: ["Tối đa 60 giây.", "Chỉ xuất 9:16.", "Chỉ xuất 9:16."],
};

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/hooks/use-local-draft", () => ({
  useLocalDraft: () => ({
    value: { topic: " Vàng ", style: "auto", seconds: 90, ratio: "16:9", count: 5, voice: "" },
    set: vi.fn(),
  }),
}));
vi.mock("@/lib/drafts", () => ({ writeDraft: vi.fn() }));
vi.mock("@/hooks/use-jobs-summary", () => ({ useActiveJobs: () => ({}) }));
vi.mock("./guide", () => ({ Guide: () => null }));
vi.mock("./LibraryOverview", () => ({ LibraryOverview: () => null }));
vi.mock("./chips", () => ({ NumberChips: () => null, StyleChip: () => null, VoiceChip: () => null }));
vi.mock("./api", () => ({
  useCreateOptions: () => ({ isSuccess: true, data: [{ style: "auto", home_max_count: 5, seconds: { max: 90 } }] }),
  usePlan: () => ({ data: plan }),
  useQuick: () => ({ mutateAsync: async () => { throw new ApiError(409, "ideas_needed", "Cần ý tưởng"); } }),
  useRecentProjects: () => ({ isPending: true }),
}));

it("passes the adjusted plan when quick creation needs manual ideas", async () => {
  render(<CreatePage />);
  fireEvent.click(screen.getByRole("button", { name: "Tạo video" }));
  await waitFor(() => expect(push).toHaveBeenCalledTimes(1));
  const url = new URL(push.mock.calls[0][0], "http://localhost");
  expect(url.pathname).toBe("/create/batch");
  expect(Object.fromEntries(url.searchParams)).toEqual({
    topic: "Vàng", engine: "local", count: "3", seconds: "60", ratio: "9:16",
  });
});

it("shows the server adjustments together once", () => {
  render(<PlanLine plan={plan} pending={false} error={null} consent={false} onConsent={vi.fn()} topicEmpty={false} />);
  expect(screen.getByText("Tối đa 60 giây. Chỉ xuất 9:16.")).toBeDefined();
});
