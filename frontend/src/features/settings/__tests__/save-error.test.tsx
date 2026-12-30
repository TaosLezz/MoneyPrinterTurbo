import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { makeQueryClient } from "@/lib/query-client";
import { usePreferences } from "@/stores/preferences";
import { GeneralPanel } from "../GeneralPanel";
import { settingsKeys } from "../api";

it("shows a settings save failure once beside the language", async ({ onTestFinished }) => {
  const report = vi.fn();
  const client = makeQueryClient(report);
  client.setQueryData(settingsKeys.values, { revision: 1 });
  client.setQueryData(["settings", "desktop-storage"], null);
  vi.stubGlobal("fetch", async () => Response.json({
    message: "Chưa lưu được.", data: { hint: "Tải lại trang." },
  }, { status: 409 }));
  const { locale, setLocale } = usePreferences.getState();
  Object.defineProperty(HTMLElement.prototype, "scrollIntoView", { configurable: true, value: vi.fn() });
  onTestFinished(() => {
    Reflect.deleteProperty(HTMLElement.prototype, "scrollIntoView");
    vi.unstubAllGlobals();
    setLocale(locale);
  });
  const user = userEvent.setup();
  render(<QueryClientProvider client={client}><GeneralPanel /></QueryClientProvider>);
  await user.click(screen.getByRole("combobox", { name: "Ngôn ngữ" }));
  await user.click(screen.getByRole("option", { name: "English" }));
  expect(await screen.findAllByText("Chưa lưu được. Tải lại trang.")).toHaveLength(1);
  expect(report).not.toHaveBeenCalled();
});
