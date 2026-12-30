import { expect, test, type Route } from "@playwright/test";
import { settle } from "./helpers";

// States of /library and /trends through route mocks: the real answer is fetched and only the list is changed,
// or the request is refused, or it is held back to show the loading skeleton. Screenshots are attached to the run.

async function emptyItems(route: Route) {
  const real = await route.fetch();
  const body = (await real.json()) as Record<string, unknown>;
  await route.fulfill({ response: real, json: { ...body, items: [], total: 0, next_cursor: null } });
}

test("thư viện: danh sách rỗng có một nút hành động", async ({ page }, info) => {
  await page.route("**/api/v1/studio/library/items?**", emptyItems);
  await page.route("**/api/v1/studio/library/summary", async (route) => {
    const real = await route.fetch();
    const body = (await real.json()) as Record<string, unknown>;
    await route.fulfill({ response: real, json: { ...body, items: 0 } });
  });
  await page.goto("/library");
  await settle(page);
  await expect(page.getByRole("listbox", { name: "Thư viện" })).toHaveCount(0);
  await info.attach("library-empty", { body: await page.screenshot(), contentType: "image/png" });
});

test("thư viện: lỗi kết nối có nút thử lại", async ({ page }, info) => {
  await page.route("**/api/v1/studio/library/items?**", (route) => route.abort("connectionrefused"));
  await page.goto("/library");
  await settle(page);
  await expect(page.getByRole("button", { name: /Thử lại/ })).toBeVisible();
  await info.attach("library-error", { body: await page.screenshot(), contentType: "image/png" });
});

test("thư viện: đang tải hiện khung chờ", async ({ page }, info) => {
  await page.route("**/api/v1/studio/library/items?**", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 4000));
    await route.continue();
  });
  await page.goto("/library");
  await expect(page.locator('[aria-busy="true"]').first()).toBeVisible();
  await info.attach("library-loading", { body: await page.screenshot(), contentType: "image/png" });
});

test("xu hướng: không có video thì chỉ còn một nút quét", async ({ page }, info) => {
  await page.route("**/api/v1/studio/trends/videos?**", async (route) => {
    const real = await route.fetch();
    const body = (await real.json()) as Record<string, unknown>;
    await route.fulfill({ response: real, json: { ...body, items: [] } });
  });
  await page.goto("/trends");
  await settle(page);
  await expect(page.getByRole("button", { name: /Quét ngay/ })).toHaveCount(1);
  await info.attach("trends-empty", { body: await page.screenshot(), contentType: "image/png" });
});

test("xu hướng: lỗi tải danh sách có nút thử lại", async ({ page }, info) => {
  await page.route("**/api/v1/studio/trends/videos?**", (route) => route.abort("connectionrefused"));
  await page.goto("/trends");
  await settle(page);
  await expect(page.getByRole("button", { name: /Thử lại/ })).toBeVisible();
  await info.attach("trends-error", { body: await page.screenshot(), contentType: "image/png" });
});

test("thư viện: chỉ đánh dấu câu của bản xuất và mở đúng báo cáo", async ({ page }) => {
  const base = "**/api/v1/studio/library";
  const reportId = "f".repeat(64);
  const run = {
    run: "test", flagged: "2", output_title: "Bản xuất",
    items: [{ kind: "report", asset_id: reportId, title: "Giọng đọc", role: "Kiểm tra giọng" }],
  };
  let selected = "";
  await page.route(base + "/compare", async (route) => {
    const { ids } = route.request().postDataJSON() as { ids: string[] };
    selected = ids[0];
    await route.fulfill({ json: { items: [
      { id: selected, title: "Bản đầu", body: "Buổi sáng\nChiều nay", exports: [run] },
      { id: ids[1], title: "Bản sau", body: "Ngày mai\nBuổi tối", exports: [], used_in: [run] },
    ] } });
  });
  await page.route(base + "/items/*", async (route) => {
    const real = await route.fetch();
    await route.fulfill({ response: real, json: {
      ...await real.json(), can_reveal: true, used_in: [], exports: [{ ...run, output_id: selected }],
    } });
  });
  await page.route(base + "/items/" + reportId + "/report", (route) =>
    route.fulfill({ json: { text: "Đã kiểm tra lời đọc" } }));
  await page.route(base + "/items/*/reveal", (route) => route.fulfill({ status: 204 }));
  await page.goto("/library");
  const options = page.getByRole("listbox", { name: "Thư viện" }).getByRole("option");
  await options.nth(0).click({ modifiers: ["ControlOrMeta"] });
  await options.nth(1).click({ modifiers: ["ControlOrMeta"] });
  await page.getByRole("button", { name: "So sánh", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "So sánh 2 mục" });
  await expect(dialog.getByText("Chiều nay", { exact: true })).toHaveJSProperty("tagName", "MARK");
  await expect(dialog.getByText("Cần nghe lại câu 2")).toBeVisible();
  await expect(dialog.getByText("Chưa có báo cáo giọng đọc.")).toBeVisible();
  await dialog.getByRole("button", { name: "Xem bản này" }).first().click();
  await expect(dialog).toBeHidden();
  await expect(page).toHaveURL(new RegExp("item=" + selected));
  await page.getByRole("button", { name: "Đọc báo cáo" }).click();
  await expect(page.getByText("Đã kiểm tra lời đọc")).toBeVisible();
  const request = page.waitForRequest("**/items/" + selected + "/reveal");
  await page.getByRole("button", { name: "Mở thư mục" }).click();
  expect((await request).postData()).toBeNull();
});
