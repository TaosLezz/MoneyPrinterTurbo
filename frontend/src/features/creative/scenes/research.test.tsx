import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { Research } from "./research";

it("links opened sources, shows checks and credits, and flags unsupported claims", () => {
  render(<Research facts={[
    { claim: "A", check: "Đo trực tiếp", sources: [
      { title: "Nguồn", url: "https://example.org", quote: "Trích dẫn" },
      { title: "Unsafe", url: "javascript:bad" },
    ] },
    { claim: "B", unverified: true, check: "UNVERIFIED" },
  ]} credits={["Tác giả"]} />);
  expect(screen.getByRole("link")).toHaveAttribute("href", "https://example.org");
  expect(screen.getByText(/Đo trực tiếp/)).toBeVisible();
  expect(screen.getByText("Chưa kiểm chứng")).toBeVisible();
  expect(screen.getByText("Tác giả")).toBeVisible();
});
