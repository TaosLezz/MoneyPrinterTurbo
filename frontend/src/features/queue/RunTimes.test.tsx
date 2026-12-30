import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import type { Job } from "@/types/job";
import { RunTimes } from "./RunTimes";

it("shows the run ID in the detail only, and the elapsed time when video metadata is missing", () => {
  const job = { engine: "vietnamese", id: "vietnamese:123", state: "done", elapsed: 75,
    outputs: [{ kind: "video", duration: 12 }] } as Job;
  const view = render(<RunTimes job={job} withId />);
  expect(screen.getByText("Mã lượt 123")).toBeDefined();
  view.rerender(<RunTimes job={job} />);
  expect(screen.queryByText(/Mã lượt/)).toBeNull();
  expect(screen.getByText("00:12")).toBeDefined();
  view.rerender(<RunTimes job={{ ...job, outputs: [] }} />);
  expect(screen.queryByText(/Thời lượng video/)).toBeNull();
  expect(screen.getByText("01:15")).toBeDefined();
  view.rerender(<RunTimes job={{ ...job, engine: "classic" }} />);
  expect(view.container.childElementCount).toBe(0);
});
