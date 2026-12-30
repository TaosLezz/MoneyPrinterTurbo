import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { FilmResearch } from "./CreativeFilmPanel";

it("hides empty research and opens the film's checks, links and credits on demand", () => {
  const view = render(<FilmResearch facts={[]} credits={[]} />);
  expect(view.container.childElementCount).toBe(0);
  const source = { title: "Báo cáo", url: "https://example.org/report" };
  const fact = { claim: "Số liệu", check: "Đã đối chiếu", kind: "fact", unverified: false, sources: [source] };
  view.rerender(<FilmResearch facts={[fact]} credits={["Tác giả"]} />);
  const button = screen.getByRole("button", { name: "Số liệu và nguồn" });
  expect(button.getAttribute("aria-expanded")).toBe("false");
  fireEvent.click(button);
  expect(screen.getByRole("link", { name: source.title }).getAttribute("href")).toBe(source.url);
  expect(screen.getByText(/Đã đối chiếu/)).toBeDefined();
  expect(screen.getByText("Tác giả")).toBeDefined();
});
