import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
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

it("two quick language changes end with the second one in the file", async ({ onTestFinished }) => {
  let revision = 1;
  let saved = "vi";
  const refused: string[] = [];
  const client = makeQueryClient(vi.fn());
  client.setQueryData(settingsKeys.values, { revision: "1", values: {} });
  client.setQueryData(["settings", "desktop-storage"], null);
  // The server keeps one revision per write and refuses a save made on an older one.
  vi.stubGlobal("fetch", async (request: Request) => {
    if (request.method !== "PATCH") return Response.json({ revision: String(revision), values: {} });
    const body = await request.json();
    await new Promise((done) => setTimeout(done, 60));
    if (body.revision !== String(revision)) {
      refused.push(body.changes["ui.language"]);
      return Response.json({ message: "Cấu hình vừa đổi." }, { status: 409 });
    }
    revision += 1;
    saved = body.changes["ui.language"];
    return Response.json({ status: "saved" });
  });
  const { locale, setLocale } = usePreferences.getState();
  Object.defineProperty(HTMLElement.prototype, "scrollIntoView", { configurable: true, value: vi.fn() });
  onTestFinished(() => {
    Reflect.deleteProperty(HTMLElement.prototype, "scrollIntoView");
    vi.unstubAllGlobals();
    setLocale(locale);
  });
  setLocale("vi");
  const user = userEvent.setup({ delay: null });
  render(<QueryClientProvider client={client}><GeneralPanel /></QueryClientProvider>);
  await user.click(screen.getByRole("combobox", { name: "Ngôn ngữ" }));
  await user.click(screen.getByRole("option", { name: "English" }));
  await user.click(screen.getByRole("combobox", { name: "Language" }));
  await user.click(screen.getByRole("option", { name: "Tiếng Việt" }));
  await waitFor(() => expect(revision).toBe(3), { timeout: 3000 });
  expect(saved).toBe("vi");
  expect(refused).toEqual([]);
});
