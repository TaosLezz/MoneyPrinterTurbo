import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { Tour } from "./index";

const replace = vi.fn();
const params = new URLSearchParams();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  usePathname: () => "/",
  useSearchParams: () => params,
}));

it("offers the tour once in the guide and again from help", async () => {
  const view = <><section><h3 id="guide">Guide</h3></section><Tour /></>;
  const label = { name: "Xem hướng dẫn từng bước" };
  const first = render(view);
  await userEvent.click(await screen.findByRole("button", label));
  expect(replace).toHaveBeenCalledWith("/settings/llm?tour=1");
  first.unmount();
  const second = render(view);
  expect(screen.queryByRole("button", label)).toBeNull();
  second.unmount();
  params.set("guide", "1");
  render(view);
  expect(await screen.findByRole("button", label)).toBeVisible();
});
