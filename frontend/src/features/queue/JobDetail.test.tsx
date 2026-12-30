import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import type { Job } from "@/types/job";
import { JobLogPanel } from "./JobDetail";

const state = vi.hoisted(() => ({ hide: true, log: vi.fn(() => ({ data: { text: "line" } })) }));
vi.mock("@/features/settings/api", () => ({
  useSettingsValues: () => ({ data: { values: { "ui.hide_log": state.hide } } }),
}));
vi.mock("./api", () => ({ useJobLog: state.log }));

it("does not fetch or display logs until the preference permits them", () => {
  const job = { id: "sample", state: "failed" } as Job;
  const panel = render(<JobLogPanel job={job} />);
  expect(screen.queryByRole("heading", { name: "Nhật ký" })).toBeNull();
  expect(state.log).not.toHaveBeenCalled();
  state.hide = false;
  panel.rerender(<JobLogPanel job={job} />);
  expect(screen.getByRole("heading", { name: "Nhật ký" })).toBeDefined();
  expect(state.log).toHaveBeenCalled();
});
