import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { AdProgress } from "./index";
import type { Job } from "@/types/job";

it("announces local recognition only for a new automatic plan, then shows reported frames", () => {
  const job = { title: "Quảng cáo", state: "running", stage: "Nhận diện sản phẩm và chọn phong cách",
    stages: [{ key: "plan", label: "Chọn mẫu", state: "running" }], progress: null } as Job;
  const view = render(<AdProgress job={job} request={{ choice: "auto", reuse_of: "old" }} />);
  expect(screen.queryByText(/Đang nhận diện/)).toBeNull();
  view.rerender(<AdProgress job={job} request={{ choice: "auto" }} />);
  expect(screen.getByText("Đang nhận diện sản phẩm trên máy và chọn mẫu…")).toBeDefined();
  expect(screen.queryByText(/chuẩn bị khung hình/)).toBeNull();
  view.rerender(<AdProgress job={{ ...job, stage: "Dựng 4 cảnh", stages: [{ ...job.stages[0], key: "render" }], progress: 0.5 }} />);
  expect(screen.queryByText(/Đang nhận diện/)).toBeNull();
  expect(screen.getByText("Khung hình 360 / 720")).toBeDefined();
});
